"""Database access. Only this module issues SQL; services work with its results."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kanjibase.db.models import (
    OPEN_STATUSES,
    ChangeOp,
    ChangeStatus,
    Entity,
    EntityVersion,
    Job,
    JobStatus,
    Proposal,
    ProposalChange,
    ProposalComment,
    ProposalStatus,
    Publication,
    Release,
    Revision,
    Suppression,
    User,
)
from kanjibase.core.config import get_settings
from kanjibase.core.errors import Conflict, InvalidData
from kanjibase.domain.documents import CONTENT_TYPES, EntityType, entity_key
from kanjibase.domain.search import SearchIndex
from kanjibase.domain.state import ContentState, Item
from kanjibase.domain.translations import (
    TRANSLATION,
    in_language,
    is_combined,
    is_translatable,
    is_translation_id,
    join,
    source_digest,
    split,
    translation_id,
    translation_key,
    unknown_languages,
)


def _chunks(values: Sequence[str], size: int = 900) -> Iterator[Sequence[str]]:
    """Bound ``IN (...)`` lists: SQLite allows a limited number of parameters."""
    for start in range(0, len(values), size):
        yield values[start : start + size]


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: str) -> User | None:
        return await self.session.get(User, user_id)

    async def by_username(self, username: str) -> User | None:
        result = await self.session.execute(select(User).where(func.lower(User.username) == username.lower()))
        return result.scalar_one_or_none()

    async def count(self) -> int:
        return (await self.session.execute(select(func.count()).select_from(User))).scalar_one()

    async def list(self) -> Sequence[User]:
        return (await self.session.execute(select(User).order_by(User.username))).scalars().all()

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user


#: (database, head revision) -> index. Content only changes through revisions,
#: so one index serves every search until the next merge.
_search_index: tuple[tuple[Any, ...], SearchIndex] | None = None


@dataclass
class Head:
    """An entry as the rest of KanjiBase sees it: its composed document
    (see :mod:`kanjibase.domain.translations`)."""

    id: str
    type: str
    key: str
    parent: str | None
    data: dict[str, Any]
    revision_id: int
    created_revision_id: int


@dataclass(frozen=True)
class VersionView:
    """One entry's composed document after one revision; ``data=None`` once deleted."""

    entity_id: str
    entity_type: str
    key: str
    op: ChangeOp
    data: dict[str, Any] | None


@dataclass(frozen=True)
class RevisionChange:
    entity_id: str
    entity_type: str
    key: str
    op: ChangeOp
    before: dict[str, Any] | None
    after: dict[str, Any] | None


def _target_of(version: EntityVersion) -> str:
    """The entry a translation version belongs to (its key is ``target:lang``)."""
    return version.key.rsplit(":", 1)[0]


class ContentRepository:
    def __init__(self, session: AsyncSession, *, primary: str | None = None, languages: list[str] | None = None) -> None:
        self.session = session
        if primary is None or languages is None:
            settings = get_settings()
            primary = primary or settings.primary_language
            languages = languages or settings.languages
        self.primary = primary
        self.languages = list(dict.fromkeys([primary, *languages]))

    # -- composing -------------------------------------------------------
    def _join(self, entity_type: str, base: dict[str, Any], translations: dict[str, dict[str, Any]]) -> dict[str, Any]:
        return join(EntityType(entity_type), base, translations, self.primary, self.languages)

    async def _translation_rows(self, target_ids: Iterable[str]) -> dict[str, dict[str, Entity]]:
        """target id -> lang -> stored translation row."""
        target_ids = list(set(target_ids))
        if not target_ids:
            return {}
        keys = [translation_key(t, lang) for t in target_ids for lang in self.languages]
        out: dict[str, dict[str, Entity]] = {}
        for chunk in _chunks(keys):
            rows = await self.session.execute(select(Entity).where(Entity.type == TRANSLATION, Entity.key.in_(chunk)))
            for row in rows.scalars().all():
                out.setdefault(row.data["target_id"], {})[row.data["lang"]] = row
        return out

    async def _heads(self, rows: Sequence[Entity]) -> list[Head]:
        translations = await self._translation_rows(r.id for r in rows if is_translatable(r.type))
        return [
            Head(
                id=r.id,
                type=r.type,
                key=r.key,
                parent=r.parent,
                data=self._join(r.type, r.data, {lang: t.data for lang, t in translations.get(r.id, {}).items()}),
                revision_id=r.revision_id,
                created_revision_id=r.created_revision_id,
            )
            for r in rows
        ]

    def _compose_all(self, rows: Iterable[tuple[str, str, dict[str, Any]]], language: str | None = None) -> ContentState:
        """The state of (id, type, data) rows, translation rows folded into their
        entries; texts in ``language`` (default: the primary language)."""
        bases: list[tuple[str, str, dict[str, Any]]] = []
        translations: dict[str, dict[str, dict[str, Any]]] = {}
        for entity_id, entity_type, data in rows:
            if entity_type == TRANSLATION:
                translations.setdefault(data["target_id"], {})[data["lang"]] = data
            else:
                bases.append((entity_id, entity_type, data))
        language = language or self.primary
        if language not in self.languages:
            raise InvalidData(f"{language} is not a configured language.")
        return ContentState(
            (
                Item(
                    entity_id,
                    EntityType(entity_type),
                    in_language(
                        EntityType(entity_type), data, translations.get(entity_id, {}), language, self.primary, self.languages
                    ),
                )
                for entity_id, entity_type, data in bases
            ),
            language=language,
        )

    # -- head ------------------------------------------------------------
    async def get(self, entity_id: str) -> Head | None:
        return (await self.get_many([entity_id])).get(entity_id)

    async def get_many(self, ids: Iterable[str]) -> dict[str, Head]:
        ids = list(set(ids))
        if not ids:
            return {}
        rows: list[Entity] = []
        for chunk in _chunks(ids):
            result = await self.session.execute(select(Entity).where(Entity.id.in_(chunk), Entity.type != TRANSLATION))
            rows.extend(result.scalars().all())
        return {head.id: head for head in await self._heads(rows)}

    async def taken_ids(self, ids: Iterable[str]) -> set[str]:
        """Which ids some stored row already has, translations included."""
        ids = list(set(ids))
        taken: set[str] = set()
        for chunk in _chunks(ids):
            taken.update((await self.session.execute(select(Entity.id).where(Entity.id.in_(chunk)))).scalars().all())
        return taken

    async def kanji_by_char(self, char: str) -> Head | None:
        result = await self.session.execute(
            select(Entity).where(Entity.type == EntityType.kanji.value, Entity.key == char)
        )
        row = result.scalars().first()
        return (await self._heads([row]))[0] if row else None

    async def kanji_ids(self, chars: Iterable[str]) -> dict[str, str]:
        """char -> entity id for the given characters (one query)."""
        chars = list(set(chars))
        if not chars:
            return {}
        rows = await self.session.execute(
            select(Entity.key, Entity.id).where(Entity.type == EntityType.kanji.value, Entity.key.in_(chars))
        )
        return {key: entity_id for key, entity_id in rows.all()}

    async def vocab_of(self, char: str) -> list[Head]:
        result = await self.session.execute(
            select(Entity).where(Entity.type == EntityType.vocab.value, Entity.parent == char)
        )
        heads = await self._heads(result.scalars().all())
        return sorted(heads, key=lambda e: (e.data.get("position", 0), e.data["tango"]))

    async def search(
        self,
        entity_type: EntityType,
        *,
        query: str | None = None,
        keys: Sequence[str] | None = None,
        tag: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[Sequence[Head], int]:
        tag = tag.strip() if tag and tag.strip() else None
        if (query and query.strip()) or tag:
            ranked = (await self.search_index()).search(entity_type, query or "", keys=keys, tag=tag)
            page = ranked[offset : offset + limit]
            found = await self.get_many(page)
            return [found[i] for i in page if i in found], len(ranked)
        stmt: Select = select(Entity).where(Entity.type == entity_type.value)
        if keys is not None:
            stmt = stmt.where(Entity.key.in_(list(keys)))
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Entity.created_revision_id, Entity.key).offset(offset).limit(limit)
        return await self._heads((await self.session.execute(stmt)).scalars().all()), total

    async def search_index(self) -> SearchIndex:
        global _search_index
        head = await self.head_revision()
        stamp = (str(self.session.bind.url), head.id if head else None, head.created_at if head else None)
        if _search_index is None or _search_index[0] != stamp:
            searched = [EntityType.kanji.value, EntityType.vocab.value]
            rows = await self.session.execute(
                select(Entity.id, Entity.type, Entity.key, Entity.data)
                .where(Entity.type.in_([*searched, TRANSLATION]))
                .order_by(Entity.created_revision_id, Entity.key)
            )
            rows = rows.tuples().all()
            keys = {entity_id: key for entity_id, entity_type, key, _ in rows if entity_type in searched}
            items = self._compose_all(
                (entity_id, entity_type, data)
                for entity_id, entity_type, _, data in rows
                if entity_type in searched or data.get("target_type") in searched
            )
            _search_index = (stamp, SearchIndex([(i.id, i.type.value, keys[i.id], i.data) for i in items]))
        return _search_index[1]

    async def counts(self) -> dict[str, int]:
        rows = await self.session.execute(
            select(Entity.type, func.count()).where(Entity.type != TRANSLATION).group_by(Entity.type)
        )
        return {t: n for t, n in rows.all()}

    async def load_state(self, language: str | None = None) -> ContentState:
        rows = (await self.session.execute(select(Entity.id, Entity.type, Entity.data))).all()
        return self._compose_all(((r.id, r.type, r.data) for r in rows), language)

    async def combined_entities(self) -> list[Head]:
        """Entries whose stored document still holds its own text (not split yet)."""
        rows = (await self.session.execute(select(Entity).where(Entity.type != TRANSLATION))).scalars().all()
        return await self._heads([r for r in rows if is_combined(r.type, r.data)])

    # -- translations ----------------------------------------------------
    def _parts(self, row: Entity, stored: dict[str, Entity]) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
        """(base, lang -> translation) of an entry; one not split yet is split in memory."""
        if is_combined(row.type, row.data):
            base, docs = split(EntityType(row.type), row.data, row.id, {}, self.primary)
            return base, {lang: doc for lang, doc in docs.items() if doc is not None}
        return row.data, {lang: t.data for lang, t in stored.items()}

    async def stored_translations(self) -> list[tuple[str, dict[str, Any]]]:
        """Every stored translation row as (id, document), by id."""
        rows = await self.session.execute(select(Entity.id, Entity.data).where(Entity.type == TRANSLATION).order_by(Entity.id))
        return [(r.id, r.data) for r in rows.all()]

    async def unsplit_translation_heads(self, ids: Iterable[str]) -> dict[str, Head]:
        """Translations, by their ids, of entries not split yet: they exist only
        as the in-memory split :meth:`entry_parts` shows."""
        wanted = set(ids)
        if not wanted:
            return {}
        rows = (await self.session.execute(select(Entity).where(Entity.type != TRANSLATION))).scalars().all()
        out: dict[str, Head] = {}
        for r in rows:
            if not is_translatable(r.type) or not is_combined(r.type, r.data):
                continue
            for lang, doc in self._parts(r, {})[1].items():
                entity_id = translation_id(r.id, lang)
                if entity_id in wanted:
                    out[entity_id] = Head(
                        entity_id, TRANSLATION, translation_key(r.id, lang), lang, doc, r.revision_id, r.created_revision_id
                    )
        return out

    async def translation_heads(self, ids: Iterable[str]) -> dict[str, Head]:
        """Stored translation documents by their own ids."""
        ids = list(set(ids))
        out: dict[str, Head] = {}
        for chunk in _chunks(ids):
            rows = await self.session.execute(select(Entity).where(Entity.id.in_(chunk), Entity.type == TRANSLATION))
            for r in rows.scalars().all():
                out[r.id] = Head(r.id, r.type, r.key, r.parent, r.data, r.revision_id, r.created_revision_id)
        return out

    async def entry_parts(self, target_ids: Iterable[str]) -> dict[str, tuple[Head, dict[str, Any], dict[str, dict[str, Any]]]]:
        """target id -> (its stored row, its language-free document, lang -> translation)."""
        target_ids = list(set(target_ids))
        rows: list[Entity] = []
        for chunk in _chunks(target_ids):
            result = await self.session.execute(
                select(Entity).where(Entity.id.in_(chunk), Entity.type.in_([t.value for t in CONTENT_TYPES]))
            )
            rows.extend(result.scalars().all())
        stored = await self._translation_rows(r.id for r in rows)
        out = {}
        for r in rows:
            base, translations = self._parts(r, stored.get(r.id, {}))
            out[r.id] = (Head(r.id, r.type, r.key, r.parent, r.data, r.revision_id, r.created_revision_id), base, translations)
        return out

    async def all_entry_parts(
        self, entity_types: Iterable[EntityType] = CONTENT_TYPES
    ) -> list[tuple[Head, dict[str, Any], dict[str, dict[str, Any]]]]:
        """:meth:`entry_parts` of every entry of the given types, in two queries."""
        types = [t.value for t in entity_types]
        rows = (await self.session.execute(select(Entity).where(Entity.type.in_([*types, TRANSLATION])))).scalars().all()
        translations: dict[str, dict[str, Entity]] = {}
        for r in rows:
            if r.type == TRANSLATION and r.data.get("lang") in self.languages:
                translations.setdefault(r.data["target_id"], {})[r.data["lang"]] = r
        out = []
        for r in rows:
            if r.type != TRANSLATION:
                base, docs = self._parts(r, translations.get(r.id, {}))
                out.append((Head(r.id, r.type, r.key, r.parent, r.data, r.revision_id, r.created_revision_id), base, docs))
        return out

    async def source_digest_of(self, target_id: str) -> str | None:
        """:func:`source_digest` of an entry as it is now; ``None`` when there is no such entry."""
        parts = (await self.entry_parts([target_id])).get(target_id)
        if parts is None:
            return None
        head, base, _ = parts
        return source_digest(head.type, base)

    async def compose_with(self, edits: dict[str, dict[str, dict[str, Any] | None]]) -> dict[str, dict[str, Any] | None]:
        """Composed documents of entries with some translations replaced
        (target id -> lang -> document, ``None`` to remove); ``None`` for an entry that is gone."""
        parts = await self.entry_parts(edits)
        out: dict[str, dict[str, Any] | None] = {}
        for target_id, langs in edits.items():
            if target_id not in parts:
                out[target_id] = None
                continue
            head, base, translations = parts[target_id]
            translations = dict(translations)
            for lang, doc in langs.items():
                if doc is None:
                    translations.pop(lang, None)
                else:
                    translations[lang] = doc
            out[target_id] = join(EntityType(head.type), base, translations, self.primary, self.languages)
        return out

    async def write_translation(
        self, *, revision_id: int, entity_id: str, op: ChangeOp, data: dict[str, Any] | None, target_id: str, lang: str
    ) -> None:
        """Create, update or delete one translation, recorded like any entry."""
        if lang not in self.languages:
            raise InvalidData(f"{lang} is not a configured language.")
        target = await self.session.get(Entity, target_id)
        if target is None or target.type == TRANSLATION:
            raise Conflict(f"Entry {target_id} no longer exists.")
        if is_combined(target.type, target.data):
            # Its text still lives in its own document: store it as translations first.
            composed = (await self._heads([target]))[0].data
            await self.write(
                revision_id=revision_id,
                entity_id=target.id,
                entity_type=EntityType(target.type),
                op=ChangeOp.update,
                data=composed,
                key=target.key,
                parent=target.parent,
            )
            await self.session.flush()
        row = await self.session.get(Entity, entity_id)
        if op is ChangeOp.create:
            if row is not None:
                raise Conflict(f"The {lang} text of {target.key} already exists.")
            row = Entity(
                id=entity_id,
                type=TRANSLATION,
                key=translation_key(target_id, lang),
                parent=lang,
                data=data,
                revision_id=revision_id,
                created_revision_id=revision_id,
            )
            self.session.add(row)
        elif row is None or row.type != TRANSLATION:
            raise Conflict(f"The {lang} text of {target.key} no longer exists.")
        elif op is ChangeOp.delete:
            await self.session.delete(row)
        else:
            row.data, row.revision_id = data, revision_id
        self._version(revision_id, row, op)
        if lang == self.primary:
            await self._rekey(revision_id, target)

    async def _rekey(self, revision_id: int, target: Entity) -> None:
        """An ordering's or asset's key is its primary-language name or title."""
        await self.session.flush()
        key = entity_key(target.type, (await self._heads([target]))[0].data)
        if key == target.key:
            return
        target.key, target.revision_id = key, revision_id
        # Splitting a combined entry above may have recorded it in this revision already.
        recorded = await self.session.scalar(
            select(EntityVersion).where(EntityVersion.revision_id == revision_id, EntityVersion.entity_id == target.id)
        )
        if recorded is None:
            self._version(revision_id, target, ChangeOp.update)
        else:
            recorded.key = key

    # -- writes ----------------------------------------------------------
    async def add_revision(self, revision: Revision) -> Revision:
        self.session.add(revision)
        await self.session.flush()
        return revision

    def _version(self, revision_id: int, row: Entity, op: ChangeOp) -> None:
        self.session.add(
            EntityVersion(
                revision_id=revision_id,
                entity_id=row.id,
                entity_type=row.type,
                key=row.key,
                op=op,
                data=None if op is ChangeOp.delete else row.data,
            )
        )

    async def write(
        self,
        *,
        revision_id: int,
        entity_id: str,
        entity_type: EntityType,
        op: ChangeOp,
        data: dict[str, Any],
        key: str,
        parent: str | None,
    ) -> None:
        """Create or update an entry from its composed document: the base row
        and each language's translation row, with a version for every row that changed."""
        unknown = unknown_languages(entity_type, data, self.languages)
        if unknown:
            raise InvalidData(f"{', '.join(unknown)} is not a configured language.")
        row = await self.session.get(Entity, entity_id)
        if op is ChangeOp.create:
            if row is not None or is_translation_id(entity_id):
                raise Conflict(f"Id {entity_id} is taken.")
            row = Entity(id=entity_id, type=entity_type.value, created_revision_id=revision_id, data={})
        elif row is None or row.type != entity_type.value:
            raise Conflict(f"{entity_type.value} {entity_id} no longer exists.")
        stored = (await self._translation_rows([entity_id])).get(entity_id, {})
        base, translations = split(entity_type, data, entity_id, {lang: t.data for lang, t in stored.items()}, self.primary)

        changed = op is ChangeOp.create or row.data != base or row.key != key
        row.key, row.parent, row.data, row.revision_id = key, parent, base, revision_id
        self.session.add(row)
        if changed:
            self._version(revision_id, row, op)

        for lang, doc in translations.items():
            current = stored.get(lang)
            if doc is None:
                if current is not None:
                    await self.session.delete(current)
                    self._version(revision_id, current, ChangeOp.delete)
                continue
            if current is None:
                current = Entity(
                    id=translation_id(entity_id, lang),
                    type=TRANSLATION,
                    key=translation_key(entity_id, lang),
                    parent=lang,
                    data=doc,
                    revision_id=revision_id,
                    created_revision_id=revision_id,
                )
                self.session.add(current)
                self._version(revision_id, current, ChangeOp.create)
            elif current.data != doc:
                current.data = doc
                current.revision_id = revision_id
                self._version(revision_id, current, ChangeOp.update)

    async def delete(self, *, revision_id: int, entity_id: str) -> bool:
        """Delete an entry with its translations; ``False`` when it is already gone."""
        row = await self.session.get(Entity, entity_id)
        if row is None or row.type == TRANSLATION:
            return False
        for translation in (await self._translation_rows([entity_id])).get(entity_id, {}).values():
            await self.session.delete(translation)
            self._version(revision_id, translation, ChangeOp.delete)
        await self.session.delete(row)
        self._version(revision_id, row, ChangeOp.delete)
        return True

    # -- history ---------------------------------------------------------
    async def head_revision(self) -> Revision | None:
        result = await self.session.execute(select(Revision).order_by(Revision.id.desc()).limit(1))
        return result.scalar_one_or_none()

    async def get_revision(self, revision_id: int) -> Revision | None:
        return await self.session.get(Revision, revision_id)

    async def revisions(self, *, offset: int = 0, limit: int = 50) -> Sequence[Revision]:
        result = await self.session.execute(select(Revision).order_by(Revision.id.desc()).offset(offset).limit(limit))
        return result.scalars().all()

    async def history_of(self, entity_id: str) -> list[tuple[VersionView, Revision]]:
        """The entry's composed document after each revision that changed it or
        one of its translations, newest first."""
        result = await self.session.execute(
            select(EntityVersion, Revision)
            .join(Revision, Revision.id == EntityVersion.revision_id)
            .where(
                (EntityVersion.entity_id == entity_id)
                | ((EntityVersion.entity_type == TRANSLATION) & EntityVersion.key.like(f"{entity_id}:%"))
            )
            .order_by(EntityVersion.revision_id, EntityVersion.id)
        )
        base: dict[str, Any] | None = None
        entity_type, key = "", ""
        translations: dict[str, dict[str, Any]] = {}
        by_revision: dict[int, tuple[Revision, list[EntityVersion]]] = {}
        for version, revision in result.tuples().all():
            by_revision.setdefault(revision.id, (revision, []))[1].append(version)
        out: list[tuple[VersionView, Revision]] = []
        for revision, versions in by_revision.values():
            op = ChangeOp.update
            for version in versions:
                if version.entity_type == TRANSLATION:
                    lang = version.key.rsplit(":", 1)[1]
                    if version.data is None:
                        translations.pop(lang, None)
                    else:
                        translations[lang] = version.data
                    continue
                op, base, entity_type, key = version.op, version.data, version.entity_type, version.key
            if not entity_type:
                continue  # translations of an entry whose own history is missing
            data = None if op is ChangeOp.delete or base is None else self._join(entity_type, base, translations)
            out.append((VersionView(entity_id, entity_type, key, op, data), revision))
        out.reverse()
        return out

    async def _versions_at(self, revision_id: int, *, entity_ids: Iterable[str] | None = None, keys: Iterable[str] | None = None) -> list[EntityVersion]:
        """Latest version of each entity at ``revision_id`` (deletions included)."""
        latest = select(EntityVersion.entity_id, func.max(EntityVersion.revision_id).label("rev")).where(
            EntityVersion.revision_id <= revision_id
        )
        if entity_ids is not None:
            latest = latest.where(EntityVersion.entity_id.in_(list(entity_ids)))
        if keys is not None:
            latest = latest.where(EntityVersion.entity_type == TRANSLATION, EntityVersion.key.in_(list(keys)))
        latest = latest.group_by(EntityVersion.entity_id).subquery()
        rows = await self.session.execute(
            select(EntityVersion)
            .join(latest, (latest.c.entity_id == EntityVersion.entity_id) & (latest.c.rev == EntityVersion.revision_id))
            .order_by(EntityVersion.id)
        )
        # A revision writes an entity at most once, but keep the last to be safe.
        return list({v.entity_id: v for v in rows.scalars().all()}.values())

    async def _composed_at(self, target_ids: list[str], revision_id: int) -> dict[str, VersionView]:
        found: dict[str, VersionView] = {}
        for chunk in _chunks(target_ids, 300):
            bases = await self._versions_at(revision_id, entity_ids=chunk)
            keys = [translation_key(t, lang) for t in chunk for lang in self.languages]
            translations: dict[str, dict[str, dict[str, Any]]] = {}
            for v in await self._versions_at(revision_id, keys=keys):
                if v.data is not None:
                    translations.setdefault(_target_of(v), {})[v.data["lang"]] = v.data
            for v in bases:
                data = None
                if v.op is not ChangeOp.delete and v.data is not None:
                    data = self._join(v.entity_type, v.data, translations.get(v.entity_id, {}))
                found[v.entity_id] = VersionView(v.entity_id, v.entity_type, v.key, v.op, data)
        return found

    async def revision_changes(self, revision_id: int) -> list[RevisionChange]:
        """What a revision did to each entry, as composed documents before and after."""
        result = await self.session.execute(
            select(EntityVersion).where(EntityVersion.revision_id == revision_id).order_by(EntityVersion.id)
        )
        targets: list[str] = []
        own_ops: dict[str, ChangeOp] = {}
        for version in result.scalars().all():
            if version.entity_type == TRANSLATION:
                target = _target_of(version)
            else:
                target = version.entity_id
                own_ops[target] = version.op
            if target not in targets:
                targets.append(target)
        after = await self._composed_at(targets, revision_id)
        before = await self._composed_at(targets, revision_id - 1)
        changes = []
        for target in targets:
            now, then = after.get(target), before.get(target)
            if now is None:
                continue
            # Only its translations changed: the entry itself was updated.
            op = own_ops.get(target, ChangeOp.update)
            changes.append(RevisionChange(target, now.entity_type, now.key, op, then.data if then else None, now.data))
        return changes

    async def state_at(self, revision_id: int, language: str | None = None) -> ContentState:
        """Rebuild the full content as it was right after ``revision_id``."""
        versions = await self._versions_at(revision_id)
        return self._compose_all(
            (
                (v.entity_id, v.entity_type, v.data)
                for v in versions
                if v.op is not ChangeOp.delete and v.data is not None
            ),
            language,
        )

    # -- releases --------------------------------------------------------
    async def releases(self) -> Sequence[Release]:
        return (await self.session.execute(select(Release).order_by(Release.id.desc()))).scalars().all()

    async def release_by_tag(self, tag: str) -> Release | None:
        return (await self.session.execute(select(Release).where(Release.tag == tag))).scalar_one_or_none()

    async def add_release(self, release: Release) -> Release:
        self.session.add(release)
        await self.session.flush()
        return release


class ProposalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, proposal_id: int) -> Proposal | None:
        return await self.session.get(Proposal, proposal_id)

    async def add(self, proposal: Proposal) -> Proposal:
        self.session.add(proposal)
        await self.session.flush()
        return proposal

    async def reload(self, proposal: Proposal) -> Proposal:
        """Load relationships after writes (async sessions cannot lazy-load)."""
        await self.session.flush()
        await self.session.refresh(proposal, ["author", "resolved_by", "changes", "comments"])
        return proposal

    async def get_change(self, change_id: int) -> ProposalChange | None:
        return await self.session.get(ProposalChange, change_id)

    async def delete_changes(self, proposal: Proposal, ids: Iterable[int]) -> None:
        ids = set(ids)
        for change in [c for c in proposal.changes if c.id in ids]:
            proposal.changes.remove(change)
        await self.session.flush()

    async def add_comment(self, comment: ProposalComment) -> ProposalComment:
        self.session.add(comment)
        await self.session.flush()
        return comment

    async def list(
        self,
        *,
        statuses: Iterable[ProposalStatus] | None = None,
        author: str | None = None,
        source: str | None = None,
        entity_id: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Proposal], int]:
        stmt = select(Proposal)
        if statuses:
            stmt = stmt.where(Proposal.status.in_(list(statuses)))
        if author:
            # "user:<id>", "client:<fingerprint>" or a free-text name.
            kind, _, value = author.partition(":")
            if kind == "user":
                stmt = stmt.where(Proposal.author_id == value)
            elif kind == "client":
                stmt = stmt.where(Proposal.client_fingerprint == value, Proposal.author_id.is_(None))
            else:
                stmt = stmt.where(Proposal.author_name == author)
        if source:
            stmt = stmt.where(Proposal.source == source)
        if entity_id:
            stmt = stmt.where(
                Proposal.id.in_(select(ProposalChange.proposal_id).where(ProposalChange.entity_id == entity_id))
            )
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Proposal.updated_at.desc()).offset(offset).limit(limit)
        return (await self.session.execute(stmt)).unique().scalars().all(), total

    async def pending_entities(self) -> dict[str, int]:
        """Entity id -> open proposal with a pending change to it."""
        stmt = (
            select(ProposalChange.entity_id, ProposalChange.proposal_id)
            .join(Proposal)
            .where(ProposalChange.status == ChangeStatus.pending, Proposal.status.in_(list(OPEN_STATUSES)))
        )
        return {entity_id: proposal_id for entity_id, proposal_id in await self.session.execute(stmt)}

    async def open_for_entities(self, ids: Iterable[str], *, exclude: int | None = None) -> Sequence[ProposalChange]:
        ids = list(set(ids))
        if not ids:
            return []
        stmt = (
            select(ProposalChange)
            .join(Proposal)
            .where(ProposalChange.entity_id.in_(ids), Proposal.status.in_(list(OPEN_STATUSES)))
        )
        if exclude is not None:
            stmt = stmt.where(Proposal.id != exclude)
        return (await self.session.execute(stmt)).scalars().all()

    async def authors(self) -> list[dict[str, Any]]:
        """Distinct proposers of open proposals, for the inbox filter."""
        rows = await self.session.execute(
            select(
                Proposal.author_id,
                Proposal.client_fingerprint,
                Proposal.author_name,
                func.count(),
                func.max(Proposal.updated_at),
            )
            .where(Proposal.status.in_(list(OPEN_STATUSES)))
            .group_by(Proposal.author_id, Proposal.client_fingerprint, Proposal.author_name)
        )
        return [
            {
                "author_id": a,
                "client": c,
                "name": n,
                "open": count,
                "last": last.isoformat() if isinstance(last, datetime) else last,
            }
            for a, c, n, count, last in rows.all()
        ]

    async def count_by(
        self,
        *,
        user_id: str | None = None,
        client: str | None = None,
        ip: str | None = None,
        since: datetime | None = None,
        open_only: bool = False,
    ) -> int:
        """Proposals of an account, or most guest proposals from this browser or
        this address — created since ``since``, or still waiting for review."""
        if user_id is not None:
            keys = [Proposal.author_id == user_id]
        else:
            keys = [
                and_(column == value, Proposal.author_id.is_(None))
                for column, value in ((Proposal.client_fingerprint, client), (Proposal.ip_fingerprint, ip))
                if value is not None
            ]
        counts = [0]
        for key in keys:
            stmt = select(func.count()).select_from(Proposal).where(key)
            if since is not None:
                stmt = stmt.where(Proposal.created_at >= since)
            if open_only:
                stmt = stmt.where(Proposal.status.in_(list(OPEN_STATUSES)))
            counts.append((await self.session.execute(stmt)).scalar_one())
        return max(counts)


class SuppressionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def all(self) -> Sequence[Suppression]:
        return (await self.session.execute(select(Suppression))).scalars().all()

    async def add(self, suppression: Suppression) -> Suppression:
        self.session.add(suppression)
        await self.session.flush()
        return suppression

    async def remove(self, finding_id: str) -> int:
        result = await self.session.execute(delete(Suppression).where(Suppression.finding_id == finding_id))
        return result.rowcount or 0


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, job_id: str) -> Job | None:
        return await self.session.get(Job, job_id)

    async def by_cache_key(self, cache_key: str) -> Job | None:
        return (await self.session.execute(select(Job).where(Job.cache_key == cache_key))).scalar_one_or_none()

    async def add(self, job: Job) -> Job:
        self.session.add(job)
        await self.session.flush()
        return job

    async def next_queued(self) -> Job | None:
        stmt = select(Job).where(Job.status == JobStatus.queued).order_by(Job.created_at).limit(1)
        if self.session.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def remove(self, job: Job) -> None:
        await self.session.delete(job)


class PublicationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, publication_id: str) -> Publication | None:
        return await self.session.get(Publication, publication_id)

    async def current(self) -> Publication | None:
        """What the public links serve: the newest finished build."""
        stmt = (
            select(Publication)
            .where(Publication.status == JobStatus.done)
            .order_by(Publication.finished_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def previous(self) -> Publication | None:
        """The finished build before the current one, kept for one more round."""
        stmt = (
            select(Publication)
            .where(Publication.status == JobStatus.done)
            .order_by(Publication.finished_at.desc())
            .offset(1)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def find(self, revision_id: int, generator_version: int) -> Publication | None:
        """The latest build of a revision."""
        stmt = (
            select(Publication)
            .where(Publication.revision_id == revision_id, Publication.generator_version == generator_version)
            .order_by(Publication.generation.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def next_requested(self) -> Publication | None:
        stmt = (
            select(Publication)
            .where(Publication.status == JobStatus.queued)
            .order_by(Publication.started_at)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def active(self) -> Publication | None:
        """The build under way or waiting, if any."""
        stmt = (
            select(Publication)
            .where(Publication.status.in_([JobStatus.queued, JobStatus.running]))
            .order_by(Publication.started_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def all(self) -> Sequence[Publication]:
        return (await self.session.execute(select(Publication))).scalars().all()

    async def remove(self, publication: Publication) -> None:
        await self.session.delete(publication)
