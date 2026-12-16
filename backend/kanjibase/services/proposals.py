"""Proposals: the pull-request workflow every content change goes through.

Anyone (signed in or not) opens a proposal; reviewers merge or reject it,
whole or change by change. A change remembers the document it was based on, so
a proposal opened before someone else's merge is replayed field by field
(:func:`kanjibase.domain.diff.merge3`) and only truly overlapping edits conflict.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from kanjibase.core.config import Settings
from kanjibase.core.errors import Conflict, Forbidden, InvalidData, NotFound, RateLimited
from kanjibase.core.security import fingerprint
from kanjibase.db.models import (
    OPEN_STATUSES,
    REVIEW_ROLES,
    ChangeOp,
    ChangeStatus,
    Proposal,
    ProposalChange,
    ProposalComment,
    ProposalSource,
    ProposalStatus,
    User,
)
from kanjibase.domain.diff import diff, merge3
from kanjibase.domain.documents import EntityType, entity_key
from kanjibase.domain.state import Overlay
from kanjibase.domain.translations import (
    TRANSLATION,
    changed_languages,
    has_text,
    is_translation_id,
    join,
    misplaced_text,
    source_digest,
    translation_id,
    translation_key,
    unknown_languages,
)
from kanjibase.repositories import ContentRepository, Head, ProposalRepository
from kanjibase.services.checks import CheckService, delta_out
from kanjibase.services.content import ContentService, PlannedChange, moved_home, validated
from kanjibase.services.limits import tier_limit


@dataclass(frozen=True)
class Author:
    """Who is acting: a signed-in user, or an anonymous browser."""

    user: User | None
    name: str = ""
    email: str | None = None
    client_token: str | None = None
    ip: str | None = None

    @property
    def is_reviewer(self) -> bool:
        return self.user is not None and self.user.role in REVIEW_ROLES

    @property
    def review_languages(self) -> frozenset[str]:
        """Languages whose texts this person may review without being a reviewer."""
        if self.user is None or self.is_reviewer:
            return frozenset()
        return frozenset(self.user.review_languages or [])

    @property
    def label(self) -> str:
        if self.user:
            return self.user.display_name or self.user.username
        return self.name.strip() or "Anonymous"


@dataclass(frozen=True)
class ChangeInput:
    op: ChangeOp
    entity_type: EntityType
    entity_id: str | None = None
    data: dict[str, Any] | None = None


def translation_target(change: ProposalChange) -> tuple[str, str]:
    """(entry id, language) of a translation change."""
    doc = change.data or change.base or {}
    return doc["target_id"], doc["lang"]


class ChangeState:
    """How a pending change relates to the current head."""

    clean = "clean"  # head is what the proposer saw
    rebased = "rebased"  # head moved, fields merge cleanly
    conflict = "conflict"  # head and proposal changed the same field
    gone = "gone"  # the entity was deleted meanwhile
    exists = "exists"  # a create collides with an existing entity


@dataclass
class Resolution:
    state: str
    data: dict[str, Any] | None
    conflicts: list[str]


def resolve(change: ProposalChange, head: Head | None, kanji_taken: bool = False) -> Resolution:
    if change.op is ChangeOp.create:
        if head is not None or kanji_taken:
            return Resolution(ChangeState.exists, change.data, [])
        return Resolution(ChangeState.clean, change.data, [])
    if head is None:
        return Resolution(ChangeState.gone, change.data, [])
    if head.data == change.base:
        return Resolution(ChangeState.clean, change.data, [])
    if change.op is ChangeOp.delete:
        # Someone edited what this proposal deletes: make the reviewer look.
        return Resolution(ChangeState.conflict, None, ["*"])
    merged = merge3(change.base or {}, head.data, change.data or {})
    if merged.clean:
        return Resolution(ChangeState.rebased, merged.merged, [])
    return Resolution(ChangeState.conflict, merged.merged, merged.conflicts)


class ProposalService:
    def __init__(
        self,
        proposals: ProposalRepository,
        content: ContentRepository,
        content_service: ContentService,
        checks: CheckService,
        settings: Settings,
    ) -> None:
        self.proposals = proposals
        self.content = content
        self.content_service = content_service
        self.checks = checks
        self.settings = settings

    # -- identity --------------------------------------------------------
    # Browser tokens and IP addresses are hashed in separate namespaces: only
    # the browser token proves ownership of an anonymous proposal, the IP is
    # used for rate limiting alone (otherwise sending someone's IP address as
    # X-KB-Client would make you the author of their proposals).
    def _fingerprint(self, kind: str, value: str | None) -> str | None:
        return fingerprint(f"{kind}:{value}", secret=self.settings.secret_key) if value else None

    def client_fingerprint(self, author: Author) -> str | None:
        return self._fingerprint("client", author.client_token)

    def ip_fingerprint(self, author: Author) -> str | None:
        return self._fingerprint("ip", author.ip)

    def is_author(self, proposal: Proposal, author: Author) -> bool:
        if author.user is not None:
            return proposal.author_id == author.user.id
        client = self.client_fingerprint(author)
        return proposal.author_id is None and client is not None and proposal.client_fingerprint == client

    async def get(self, proposal_id: int) -> Proposal:
        proposal = await self.proposals.get(proposal_id)
        if proposal is None:
            raise NotFound(f"Proposal #{proposal_id} not found.")
        return proposal

    # -- creating --------------------------------------------------------
    async def _check_moves(self, changes: Sequence[ProposalChange]) -> None:
        """A word can only move to a kanji that exists or that the proposal creates.

        Checked again on merge, when the kanji may have gone meanwhile.
        """
        homes = {
            home
            for c in changes
            if c.op is ChangeOp.update and (home := moved_home(EntityType(c.entity_type), c.base, c.data))
        }
        planned = [PlannedChange(c.entity_id, EntityType(c.entity_type), c.op, c.data) for c in changes]
        missing = await self.content_service.missing_kanji(homes, planned)
        if missing:
            raise InvalidData(f"Kanji {', '.join(sorted(missing))} is not in the database; add it before moving words to it.")

    async def _prepare(
        self, inputs: Sequence[ChangeInput], context: Sequence[ProposalChange] = ()
    ) -> list[ProposalChange]:
        if not inputs:
            raise InvalidData("A proposal needs at least one change.")
        texts = [(n, i) for n, i in enumerate(inputs) if i.entity_type is EntityType.translation]
        entries = [i for i in inputs if i.entity_type is not EntityType.translation]
        heads = await self.content.get_many(i.entity_id for i in entries if i.entity_id)
        taken = await self.content.taken_ids(i.entity_id for i in entries if i.entity_id and i.op is ChangeOp.create)
        changes: list[ProposalChange] = await self._prepare_translations(texts)
        seen: set[str] = {c.entity_id for c in changes}
        for index, item in enumerate(inputs):
            if item.entity_type is EntityType.translation:
                continue
            entity_id = item.entity_id or str(uuid.uuid4())
            if entity_id in seen:
                raise InvalidData(f"Entry {entity_id} is changed twice in one proposal.")
            seen.add(entity_id)
            head = heads.get(entity_id)
            if item.op is ChangeOp.create:
                if head is not None or entity_id in taken:
                    raise Conflict(f"Entry {entity_id} already exists.")
                if is_translation_id(entity_id):
                    raise InvalidData(f"Id {entity_id} is reserved; leave it out to get a new one.")
                base, data = None, validated(item.entity_type, item.data)
            else:
                if head is None:
                    raise NotFound(f"Entry {entity_id} not found.")
                if head.type != item.entity_type.value:
                    raise InvalidData(f"Entry {entity_id} is a {head.type}, not a {item.entity_type.value}.")
                base = head.data
                data = None if item.op is ChangeOp.delete else validated(item.entity_type, item.data, base)
                if item.op is ChangeOp.update and data == base:
                    continue  # nothing changed — not worth a reviewer's time
            self._check_languages(item.entity_type, data)
            changes.append(
                ProposalChange(
                    position=index,
                    entity_type=item.entity_type.value,
                    entity_id=entity_id,
                    op=item.op,
                    base=base,
                    data=data,
                )
            )
        if not changes:
            raise InvalidData("The proposal does not change anything.")
        changes.sort(key=lambda c: c.position)
        self._check_text_apart([*context, *changes])
        await self._check_moves([*context, *changes])
        return changes

    async def _prepare_translations(
        self, texts: Sequence[tuple[int, ChangeInput]]
    ) -> list[ProposalChange]:
        """Changes to one entry's text in one language."""
        if not texts:
            return []
        stored = await self.content.translation_heads(i.entity_id for _, i in texts if i.entity_id)
        unresolved = [i.entity_id for _, i in texts if i.op is ChangeOp.delete and not i.data and i.entity_id not in stored]
        stored |= await self.content.unsplit_translation_heads(unresolved)
        wanted: list[tuple[int, ChangeInput, dict[str, Any] | None, str, str]] = []
        seen: set[tuple[str, str]] = set()
        for index, item in texts:
            data = None
            if item.op is ChangeOp.delete:
                doc = item.data or (stored[item.entity_id].data if item.entity_id in stored else None)
                if not doc or "target_id" not in doc or "lang" not in doc:
                    raise NotFound(f"Translation {item.entity_id} not found.")
            else:
                data = validated(EntityType.translation, item.data)
                doc = data
                misplaced = misplaced_text(data)
                if misplaced:
                    raise InvalidData(f"A {data['target_type']} has no {', '.join(misplaced)} to translate.")
                if not has_text(data):
                    raise InvalidData("The translation is empty — delete it instead.")
            target_id, lang = doc["target_id"], doc["lang"]
            if lang not in self.content.languages:
                raise InvalidData(f"{lang} is not a language of this database (it has {', '.join(self.content.languages)}).")
            if item.entity_id and item.entity_id != translation_id(target_id, lang):
                raise InvalidData(f"Translation {item.entity_id} is not the {lang} text of {target_id}.")
            if (target_id, lang) in seen:
                raise InvalidData(f"The {lang} text of {target_id} is changed twice in one proposal.")
            seen.add((target_id, lang))
            wanted.append((index, item, data, target_id, lang))

        parts = await self.content.entry_parts(target_id for _, _, _, target_id, _ in wanted)
        changes = []
        for index, item, data, target_id, lang in wanted:
            entity_id = translation_id(target_id, lang)
            if target_id not in parts:
                raise NotFound(f"Entry {target_id} not found.")
            head, base_doc, translations = parts[target_id]
            if data is not None and data["target_type"] != head.type:
                raise InvalidData(f"Entry {target_id} is a {head.type}, not a {data['target_type']}.")
            current = translations.get(lang)
            if item.op is ChangeOp.create and current is not None:
                raise Conflict(f"{head.key} already has a {lang} text; edit it instead.")
            if item.op is not ChangeOp.create and current is None:
                raise NotFound(f"{head.key} has no {lang} text yet.")
            if data is not None:
                # Written against the entry as the translator sees it now.
                data["source"] = source_digest(head.type, base_doc)
                if item.op is ChangeOp.update and data == current:
                    continue
            changes.append(
                ProposalChange(
                    position=index,
                    entity_type=EntityType.translation.value,
                    entity_id=entity_id,
                    op=item.op,
                    base=current,
                    data=data,
                )
            )
        self._check_primary_texts(changes, parts)
        return changes

    def _check_primary_texts(
        self, changes: Sequence[ProposalChange], parts: dict[str, tuple[Head, dict[str, Any], dict[str, dict[str, Any]]]]
    ) -> None:
        """A primary-language text change must leave the entry valid, as an entry
        edit must: an ordering keeps its name there, an asset its title."""
        primary = self.content.primary
        for change in changes:
            target_id, lang = translation_target(change)
            if lang != primary:
                continue
            head, base, translations = parts[target_id]
            texts = {**translations, lang: change.data}
            entity_type = EntityType(head.type)
            validated(entity_type, join(entity_type, base, {k: v for k, v in texts.items() if v is not None}, primary, self.content.languages))

    @staticmethod
    def _check_text_apart(changes: Sequence[ProposalChange]) -> None:
        """An entry and its own translations are not changed in one proposal:
        the entry's document carries its text too, so the two would overwrite each other."""
        entries = {c.entity_id for c in changes if c.entity_type != TRANSLATION}
        clash = sorted({translation_target(c)[0] for c in changes if c.entity_type == TRANSLATION} & entries)
        if clash:
            raise InvalidData(
                f"Entry {', '.join(clash)} is edited along with its translations; propose them separately."
            )

    async def heads_of(self, changes: Sequence[ProposalChange]) -> dict[str, Head]:
        """Current documents the changes apply to: entries composed, translations as stored."""
        heads = await self.content.get_many(c.entity_id for c in changes if c.entity_type != TRANSLATION)
        texts = [c for c in changes if c.entity_type == TRANSLATION]
        if texts:
            parts = await self.content.entry_parts(translation_target(c)[0] for c in texts)
            for change in texts:
                target_id, lang = translation_target(change)
                found = parts.get(target_id)
                doc = found[2].get(lang) if found else None
                if found and doc is not None:
                    entry = found[0]
                    heads[change.entity_id] = Head(
                        change.entity_id, TRANSLATION, translation_key(target_id, lang), lang, doc,
                        entry.revision_id, entry.created_revision_id,
                    )
        return heads

    async def keys_of(self, changes: Sequence[ProposalChange]) -> dict[str, str]:
        """Display key per changed id; a translation reads as its entry's key and language."""
        texts = [c for c in changes if c.entity_type == TRANSLATION]
        targets = await self.content.get_many(translation_target(c)[0] for c in texts)
        out = {}
        for change in changes:
            if change.entity_type == TRANSLATION:
                target_id, lang = translation_target(change)
                target = targets.get(target_id)
                out[change.entity_id] = f"{target.key if target else target_id} ({lang})"
        return out

    def scope_of(self, change: ProposalChange, override: tuple[dict[str, Any] | None, dict[str, Any]] | None = None) -> set[str] | None:
        """Languages a change only alters text in; ``None`` when it alters more than text.

        ``override`` is (current document, reviewer's document): an override
        replaces the current document, not the one the proposer saw, so that
        is what it is measured against.
        """
        if change.entity_type == TRANSLATION:
            return {translation_target(change)[1]}
        before, after = (change.base, change.data) if override is None else override
        if change.op is not ChangeOp.update or before is None or after is None:
            return None
        return changed_languages(EntityType(change.entity_type), before, after, self.content.primary)

    def may_review(
        self,
        author: Author,
        changes: Sequence[ProposalChange],
        overrides: dict[int, tuple[dict[str, Any] | None, dict[str, Any]]] | None = None,
    ) -> bool:
        if author.is_reviewer:
            return True
        languages = author.review_languages
        if not languages or not changes:
            return False
        overrides = overrides or {}
        for change in changes:
            scope = self.scope_of(change, overrides.get(change.id))
            if scope is None or not scope <= languages:
                return False
        return True

    def _require_review(
        self,
        author: Author,
        changes: Sequence[ProposalChange],
        overrides: dict[int, tuple[dict[str, Any] | None, dict[str, Any]]] | None = None,
    ) -> User:
        if not self.may_review(author, changes, overrides):
            if author.review_languages:
                raise Forbidden(
                    f"You review texts in {', '.join(sorted(author.review_languages))}; "
                    "these changes need a reviewer."
                )
            raise Forbidden("Only reviewers can do this.")
        return author.user  # type: ignore[return-value]

    def _check_languages(self, entity_type: EntityType, data: dict[str, Any] | None) -> None:
        unknown = unknown_languages(entity_type, data or {}, self.content.languages)
        if unknown:
            raise InvalidData(
                f"{', '.join(unknown)} is not a language of this database (it has {', '.join(self.content.languages)})."
            )

    async def _rate_limit(self, author: Author) -> None:
        s = self.settings
        # Guests per browser and per address, so rotating browser tokens does not help.
        who = {
            "user_id": author.user.id if author.user else None,
            "client": self.client_fingerprint(author),
            "ip": self.ip_fingerprint(author),
        }
        hint = " or sign in" if author.user is None else ""
        per_hour = tier_limit(author, s.anonymous_proposals_per_hour, s.contributor_proposals_per_hour)
        if per_hour is not None:
            since = datetime.now(timezone.utc) - timedelta(hours=1)
            if await self.proposals.count_by(**who, since=since) >= per_hour:
                raise RateLimited(f"Too many proposals in the last hour — please try again later{hint}.")
        open_limit = tier_limit(author, s.anonymous_open_proposals, s.contributor_open_proposals)
        if open_limit is not None and await self.proposals.count_by(**who, open_only=True) >= open_limit:
            raise RateLimited(
                f"You have {open_limit} proposals waiting for review — add to one of them, "
                f"or wait until some are reviewed{hint}."
            )

    def _check_size(self, author: Author, count: int) -> None:
        limit = tier_limit(author, self.settings.anonymous_proposal_changes, self.settings.contributor_proposal_changes)
        if limit is not None and count > limit:
            hint = " Sign in to propose more at once." if author.user is None else ""
            raise InvalidData(f"A proposal can hold at most {limit} changes — split it into several.{hint}")

    async def create(
        self,
        *,
        title: str,
        description: str,
        changes: Sequence[ChangeInput],
        author: Author,
        source: ProposalSource = ProposalSource.web,
    ) -> Proposal:
        await self._rate_limit(author)
        if source is ProposalSource.web:  # imports and fixes are big by nature
            self._check_size(author, len(changes))
        prepared = await self._prepare(changes)
        head = await self.content.head_revision()
        proposal = Proposal(
            title=title.strip() or _default_title(prepared),
            description=description,
            source=source,
            author_id=author.user.id if author.user else None,
            author_name=author.label,
            # Only guests leave a contact here; account emails stay on the user record.
            author_email=author.email if author.user is None else None,
            # Without a browser token a guest proposal has no owner (cannot be
            # edited or withdrawn later); the IP never stands in for it.
            client_fingerprint=self.client_fingerprint(author) if author.user is None else None,
            ip_fingerprint=self.ip_fingerprint(author),
            base_revision_id=head.id if head else None,
            changes=prepared,
        )
        await self.proposals.add(proposal)
        await self._refresh_summary(proposal)
        return proposal

    # -- editing ---------------------------------------------------------
    def _require_editable(self, proposal: Proposal, author: Author) -> None:
        if proposal.status not in OPEN_STATUSES:
            raise Conflict("Only open proposals can be edited.")
        if not (self.is_author(proposal, author) or author.is_reviewer):
            raise Forbidden("Only the author or a reviewer can edit this proposal.")

    async def edit_change(self, proposal: Proposal, change_id: int, data: dict[str, Any] | None, author: Author) -> None:
        self._require_editable(proposal, author)
        change = next((c for c in proposal.changes if c.id == change_id), None)
        if change is None or change.status is not ChangeStatus.pending:
            raise NotFound("Pending change not found.")
        if change.op is ChangeOp.delete:
            raise InvalidData("A deletion has no document to edit.")
        if change.entity_type == TRANSLATION:
            await self._edit_translation(change, data)
        else:
            head = await self.content.get(change.entity_id) if change.op is ChangeOp.update else None
            change.data = validated(EntityType(change.entity_type), data, head.data if head else change.base)
            self._check_languages(EntityType(change.entity_type), change.data)
            if head is not None:
                # Re-based on the current head: the editor saw the latest version.
                change.base = head.data
        await self._check_moves([c for c in proposal.changes if c.status is ChangeStatus.pending])
        proposal.status = ProposalStatus.open
        proposal.updated_at = datetime.now(timezone.utc)
        await self._refresh_summary(proposal)

    async def _edit_translation(self, change: ProposalChange, data: dict[str, Any] | None) -> None:
        target = translation_target(change)
        doc = validated(EntityType.translation, data)
        if (doc["target_id"], doc["lang"]) != target:
            raise InvalidData("A translation change stays with its entry and language.")
        misplaced = misplaced_text(doc)
        if misplaced:
            raise InvalidData(f"A {doc['target_type']} has no {', '.join(misplaced)} to translate.")
        if not has_text(doc):
            raise InvalidData("The translation is empty — delete it instead.")
        digest = await self.content.source_digest_of(target[0])
        if digest is None:
            raise Conflict(f"Entry {target[0]} no longer exists.")
        doc["source"] = digest
        change.data = doc
        if change.op is ChangeOp.update:
            head = (await self.heads_of([change])).get(change.entity_id)
            if head is not None:
                change.base = head.data

    async def add_changes(self, proposal: Proposal, inputs: Sequence[ChangeInput], author: Author) -> None:
        self._require_editable(proposal, author)
        taken = {c.entity_id for c in proposal.changes}
        clash = [i.entity_id for i in inputs if i.entity_id in taken]
        if clash:
            raise InvalidData("These entries are already part of the proposal; edit those changes instead.")
        offset = max((c.position for c in proposal.changes), default=-1) + 1
        pending = [c for c in proposal.changes if c.status is ChangeStatus.pending]
        # The proposal's author may be a guest with a reviewer adding to it; the actor's tier counts.
        if proposal.source is ProposalSource.web:
            self._check_size(author, len(pending) + len(inputs))
        for change in await self._prepare(inputs, pending):
            change.position += offset
            proposal.changes.append(change)
        proposal.status = ProposalStatus.open
        await self.proposals.session.flush()
        await self._refresh_summary(proposal)

    async def remove_change(self, proposal: Proposal, change_id: int, author: Author) -> None:
        self._require_editable(proposal, author)
        pending = [c for c in proposal.changes if c.status is ChangeStatus.pending]
        if change_id not in {c.id for c in pending}:
            raise NotFound("Pending change not found.")
        if len(pending) == 1:
            raise InvalidData("That is the last change — withdraw the proposal instead.")
        await self.proposals.delete_changes(proposal, [change_id])
        await self._refresh_summary(proposal)

    async def withdraw(self, proposal: Proposal, author: Author) -> None:
        if proposal.status not in OPEN_STATUSES:
            raise Conflict("Only open proposals can be withdrawn.")
        if not self.is_author(proposal, author):
            raise Forbidden("Only the author can withdraw a proposal.")
        proposal.status = ProposalStatus.withdrawn
        proposal.resolved_at = datetime.now(timezone.utc)

    async def comment(self, proposal: Proposal, body: str, author: Author, change_id: int | None = None) -> ProposalComment:
        if not body.strip():
            raise InvalidData("Comment is empty.")
        if author.user is None and not self.is_author(proposal, author):
            raise Forbidden("Sign in to comment on other people's proposals.")
        return await self.proposals.add_comment(
            ProposalComment(
                proposal_id=proposal.id,
                change_id=change_id,
                author_id=author.user.id if author.user else None,
                author_name=author.label,
                body=body.strip(),
            )
        )

    # -- reviewing -------------------------------------------------------
    async def _resolutions(self, changes: Sequence[ProposalChange]) -> dict[int, Resolution]:
        heads = await self.heads_of(changes)
        new_kanji = [
            c for c in changes if c.op is ChangeOp.create and c.entity_type == EntityType.kanji.value and c.data
        ]
        taken = await self.content.kanji_ids(c.data["char"] for c in new_kanji)  # type: ignore[index]
        new_ids = {c.id for c in new_kanji}
        out = {}
        for change in changes:
            is_taken = change.id in new_ids and change.data["char"] in taken  # type: ignore[index]
            out[change.id] = resolve(change, heads.get(change.entity_id), is_taken)
        return out

    def _selected(self, proposal: Proposal, change_ids: Sequence[int] | None) -> list[ProposalChange]:
        pending = [c for c in proposal.changes if c.status is ChangeStatus.pending]
        if change_ids is None:
            return pending
        wanted = set(change_ids)
        selected = [c for c in pending if c.id in wanted]
        if len(selected) != len(wanted):
            raise NotFound("Some of the selected changes are not pending in this proposal.")
        return selected

    def _settle(self, proposal: Proposal, reviewer: User) -> None:
        if any(c.status is ChangeStatus.pending for c in proposal.changes):
            return
        accepted = any(c.status is ChangeStatus.accepted for c in proposal.changes)
        proposal.status = ProposalStatus.merged if accepted else ProposalStatus.rejected
        proposal.resolved_by_id = reviewer.id
        proposal.resolved_at = datetime.now(timezone.utc)

    async def merge(
        self,
        proposal: Proposal,
        author: Author,
        *,
        change_ids: Sequence[int] | None = None,
        message: str | None = None,
        overrides: dict[int, dict[str, Any]] | None = None,
    ) -> int:
        """Merge the selected (default: all pending) changes; returns the revision id.

        ``overrides`` replaces a change's document — how a reviewer resolves a
        conflict or tweaks a contribution while merging it.
        """
        if proposal.status not in OPEN_STATUSES:
            raise Conflict(f"Proposal #{proposal.id} is {proposal.status.value}.")
        selected = self._selected(proposal, change_ids)
        if not selected:
            raise InvalidData("No pending changes to merge.")
        overrides = overrides or {}
        heads = await self.heads_of([c for c in selected if c.id in overrides])
        reviewer = self._require_review(
            author,
            selected,
            {
                change.id: (heads[change.entity_id].data if change.entity_id in heads else None, overrides[change.id])
                for change in selected
                if change.id in overrides
            },
        )
        resolutions = await self._resolutions(selected)
        keys = await self.keys_of(selected)

        planned: list[PlannedChange] = []
        blocked = []
        for change in selected:
            resolution = resolutions[change.id]
            entity_type = EntityType(change.entity_type)
            target = translation_target(change) if entity_type is EntityType.translation else None
            if change.id in overrides:
                head = heads.get(change.entity_id)
                data = validated(entity_type, overrides[change.id], head.data if head else change.base)
                if target is not None:
                    if (data["target_id"], data["lang"]) != target:
                        raise InvalidData("A translation change stays with its entry and language.")
                    data["source"] = await self.content.source_digest_of(target[0]) or ""
                op = ChangeOp.create if change.op is ChangeOp.create and resolution.state != ChangeState.exists else ChangeOp.update
                if resolution.state == ChangeState.gone:
                    op = ChangeOp.create
                planned.append(PlannedChange(change.entity_id, entity_type, op, data, target))
                continue
            if resolution.state in (ChangeState.clean, ChangeState.rebased):
                planned.append(PlannedChange(change.entity_id, entity_type, change.op, resolution.data, target))
            elif resolution.state == ChangeState.gone and change.op is ChangeOp.delete:
                continue  # already gone: nothing to do, still counts as accepted
            else:
                blocked.append(
                    {
                        "change_id": change.id,
                        "key": keys.get(change.entity_id) or entity_key(entity_type, change.data or change.base or {}),
                        "state": resolution.state,
                        "fields": resolution.conflicts,
                    }
                )
        if blocked:
            raise Conflict("Some changes conflict with the current data and need resolving.", details=blocked)

        revision = None
        if planned:
            revision = await self.content_service.commit(
                planned,
                message=message or f"#{proposal.id} {proposal.title}",
                author=reviewer,
                proposer=proposal.author_name,
                proposal_id=proposal.id,
            )
            proposal.merged_revision_id = revision.id
        for change in selected:
            change.status = ChangeStatus.accepted
        self._settle(proposal, reviewer)
        proposal.updated_at = datetime.now(timezone.utc)
        await self.proposals.session.flush()
        return revision.id if revision else proposal.merged_revision_id or 0

    async def reject(
        self,
        proposal: Proposal,
        author: Author,
        *,
        change_ids: Sequence[int] | None = None,
        reason: str = "",
    ) -> None:
        if proposal.status not in OPEN_STATUSES:
            raise Conflict(f"Proposal #{proposal.id} is {proposal.status.value}.")
        selected = self._selected(proposal, change_ids)
        reviewer = self._require_review(author, selected)
        for change in selected:
            change.status = ChangeStatus.rejected
        if reason.strip():
            await self.comment(proposal, reason, author)
        self._settle(proposal, reviewer)
        proposal.updated_at = datetime.now(timezone.utc)
        await self.proposals.session.flush()

    async def request_changes(self, proposal: Proposal, author: Author, reason: str) -> None:
        if proposal.status not in OPEN_STATUSES:
            raise Conflict(f"Proposal #{proposal.id} is {proposal.status.value}.")
        self._require_review(author, self._selected(proposal, None))
        proposal.status = ProposalStatus.changes_requested
        await self.comment(proposal, reason or "Changes requested.", author)

    async def bulk(self, ids: Sequence[int], action: str, author: Author, reason: str = "") -> list[dict[str, Any]]:
        if not (author.is_reviewer or author.review_languages):
            raise Forbidden("Only reviewers can do this.")
        results = []
        for proposal_id in ids:
            try:
                async with self.proposals.session.begin_nested():
                    proposal = await self.get(proposal_id)
                    if action == "merge":
                        await self.merge(proposal, author)
                    elif action == "reject":
                        await self.reject(proposal, author, reason=reason)
                    else:
                        raise InvalidData(f"Unknown action {action!r}.")
                results.append({"id": proposal_id, "ok": True})
            except (Conflict, NotFound, InvalidData, Forbidden) as exc:
                results.append({"id": proposal_id, "ok": False, "error": exc.message, "details": exc.details})
        return results

    # -- views -----------------------------------------------------------
    async def _overlay(self, proposal: Proposal) -> tuple[list[Overlay], dict[int, Resolution]]:
        pending = [c for c in proposal.changes if c.status is ChangeStatus.pending]
        resolutions = await self._resolutions(pending)
        overlay = [
            Overlay(c.entity_id, EntityType(c.entity_type), None if c.op is ChangeOp.delete else resolutions[c.id].data)
            for c in pending
            if c.entity_type != TRANSLATION
        ]
        # A translation shows in the checks as the entry it belongs to, with that text in place.
        edits: dict[str, dict[str, dict[str, Any] | None]] = {}
        for change in pending:
            if change.entity_type == TRANSLATION:
                target_id, lang = translation_target(change)
                edits.setdefault(target_id, {})[lang] = None if change.op is ChangeOp.delete else resolutions[change.id].data
        if edits:
            composed = await self.content.compose_with(edits)
            types = {h.id: h.type for h in (await self.content.get_many(edits)).values()}
            overlay += [
                Overlay(target_id, EntityType(types[target_id]), doc)
                for target_id, doc in composed.items()
                if doc is not None
            ]
        return overlay, resolutions

    async def _refresh_summary(self, proposal: Proposal) -> None:
        overlay, _ = await self._overlay(proposal)
        if not overlay:
            return
        delta, _ = await self.checks.delta(overlay)
        proposal.check_summary = delta.summary()["introduced"]

    async def detail(
        self,
        proposal: Proposal,
        author: Author,
        *,
        offset: int = 0,
        limit: int | None = None,
        query: str | None = None,
        state: str | None = None,
    ) -> dict[str, Any]:
        """Full review view. Large (import) proposals page their changes; the
        checks always cover the whole proposal."""
        overlay, resolutions = await self._overlay(proposal)
        heads = await self.heads_of(proposal.changes)
        keys = await self.keys_of(proposal.changes)
        delta_data = None
        if overlay:
            delta, _ = await self.checks.delta(overlay)
            delta_data = delta_out(delta)
            proposal.check_summary = delta.summary()["introduced"]
        others = await self.proposals.open_for_entities((c.entity_id for c in proposal.changes), exclude=proposal.id)
        overlapping = sorted({c.proposal_id for c in others})

        listed = []
        for change in proposal.changes:
            entity_type = EntityType(change.entity_type)
            key = keys.get(change.entity_id) or entity_key(entity_type, change.data or change.base or {})
            resolution = resolutions.get(change.id)
            if query and query not in key and query != change.entity_id:
                continue
            if state and (resolution.state if resolution else change.status.value) != state:
                continue
            listed.append(change)
        page = listed[offset : offset + limit if limit else None]

        changes = []
        for change in page:
            head = heads.get(change.entity_id)
            resolution = resolutions.get(change.id)
            entity_type = EntityType(change.entity_type)
            after = resolution.data if resolution and change.op is not ChangeOp.delete else change.data
            changes.append(
                {
                    "id": change.id,
                    "op": change.op.value,
                    "entity_type": change.entity_type,
                    "entity_id": change.entity_id,
                    "key": keys.get(change.entity_id)
                    or entity_key(entity_type, change.data or change.base or (head.data if head else {})),
                    "target": _target_out(change),
                    "status": change.status.value,
                    "state": resolution.state if resolution else None,
                    "conflicts": resolution.conflicts if resolution else [],
                    "base": change.base,
                    "data": change.data,
                    "head": head.data if head else None,
                    "result": after,
                    "diff": [d.as_dict() for d in diff(change.base, change.data)],
                    # What merging would do to the data as it is now.
                    "diff_from_head": [d.as_dict() for d in diff(head.data if head else None, after)]
                    if change.status is ChangeStatus.pending
                    else None,
                }
            )
        return {
            **proposal_summary(proposal, show_contact=author.is_reviewer or self.is_author(proposal, author)),
            "changes": changes,
            "change_total": len(listed),
            "states": _count_states(proposal, resolutions),
            "checks": delta_data,
            "comments": [
                {
                    "id": c.id,
                    "author": c.author_name,
                    "author_id": c.author_id,
                    "change_id": c.change_id,
                    "body": c.body,
                    "created_at": c.created_at.isoformat(),
                }
                for c in proposal.comments
            ],
            "overlapping_proposals": overlapping,
            "permissions": {
                "edit": proposal.status in OPEN_STATUSES and (self.is_author(proposal, author) or author.is_reviewer),
                "review": proposal.status in OPEN_STATUSES
                and self.may_review(author, [c for c in proposal.changes if c.status is ChangeStatus.pending]),
                "withdraw": proposal.status in OPEN_STATUSES and self.is_author(proposal, author),
            },
        }


def _target_out(change: ProposalChange) -> dict[str, str] | None:
    """The entry and language a translation change belongs to."""
    if change.entity_type != TRANSLATION:
        return None
    doc = change.data or change.base or {}
    return {"id": doc["target_id"], "type": doc["target_type"], "lang": doc["lang"]}


def _count_states(proposal: Proposal, resolutions: dict[int, Resolution]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for change in proposal.changes:
        resolution = resolutions.get(change.id)
        name = resolution.state if resolution else change.status.value
        counts[name] = counts.get(name, 0) + 1
    return counts


def _default_title(changes: Sequence[ProposalChange]) -> str:
    first = changes[0]
    key = entity_key(EntityType(first.entity_type), first.data or first.base or {})
    verb = {"create": "Add", "update": "Edit", "delete": "Remove"}[first.op.value]
    more = f" and {len(changes) - 1} more" if len(changes) > 1 else ""
    return f"{verb} {first.entity_type} {key}{more}"


def proposal_summary(proposal: Proposal, *, show_contact: bool = False) -> dict[str, Any]:
    """``show_contact``: include the guest's e-mail — only for reviewers and the author."""
    counts = {"create": 0, "update": 0, "delete": 0}
    statuses = {s.value: 0 for s in ChangeStatus}
    keys = []
    for change in proposal.changes:
        counts[change.op.value] += 1
        statuses[change.status.value] += 1
        if len(keys) < 8:
            keys.append(entity_key(EntityType(change.entity_type), change.data or change.base or {}))
    return {
        "id": proposal.id,
        "title": proposal.title,
        "description": proposal.description,
        "status": proposal.status.value,
        "source": proposal.source.value,
        "author": {
            "name": proposal.author_name,
            "user_id": proposal.author_id,
            "username": proposal.author.username if proposal.author else None,
            "role": proposal.author.role.value if proposal.author else None,
            "client": proposal.client_fingerprint if proposal.author_id is None else None,
            "anonymous": proposal.author_id is None,
            "email": proposal.author_email if show_contact else None,
        },
        "trusted": proposal.author_id is not None,
        "base_revision_id": proposal.base_revision_id,
        "merged_revision_id": proposal.merged_revision_id,
        "resolved_by": proposal.resolved_by.username if proposal.resolved_by else None,
        "resolved_at": proposal.resolved_at.isoformat() if proposal.resolved_at else None,
        "created_at": proposal.created_at.isoformat(),
        "updated_at": proposal.updated_at.isoformat(),
        "counts": counts,
        "change_status": statuses,
        "keys": keys,
        "check_summary": proposal.check_summary or {},
        "comment_count": len(proposal.comments),
    }
