"""Field-level diffs and three-way merges of documents.

Documents are shallow enough that the top-level field is the right unit: a
reviewer sees "meaning.cs changed" or "onyomi gained キョウ", and two proposals
touching different fields of the same kanji merge cleanly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_MISSING = object()


@dataclass(frozen=True)
class FieldChange:
    field: str
    before: Any
    after: Any
    #: For list fields of plain values: what was added / removed.
    added: list[Any] | None = None
    removed: list[Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"field": self.field, "before": self.before, "after": self.after}
        if self.added is not None:
            out["added"] = self.added
            out["removed"] = self.removed
        return out


#: Lists of small objects that are still shown as added / removed items.
ITEM_LISTS = ("onyomi", "kunyomi")


def _is_scalar_list(value: Any) -> bool:
    return isinstance(value, list) and all(not isinstance(v, (dict, list)) for v in value)


def _readings(value: Any) -> Any:
    """Readings stored before they had an importance are plain strings."""
    if not isinstance(value, list):
        return value
    return [{"text": v, "significance": 0} if isinstance(v, str) else v for v in value]


def _both(old: Any, new: Any, kind: type) -> bool:
    """Both values are ``kind`` or missing, and at least one is present."""
    values = [v for v in (old, new) if v is not None]
    return bool(values) and all(isinstance(v, kind) for v in values)


def diff(before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[FieldChange]:
    """Changed fields between two documents. Nested dicts (``meaning``) are
    expanded one level so per-language edits show as ``meaning.cs``."""
    before = before or {}
    after = after or {}
    changes: list[FieldChange] = []
    for key in dict.fromkeys([*after, *before]):
        old, new = before.get(key), after.get(key)
        if key in ITEM_LISTS:
            old, new = _readings(old), _readings(new)
        if old == new:
            continue
        if _both(old, new, dict):
            old_d, new_d = old or {}, new or {}
            for sub in sorted(set(old_d) | set(new_d)):
                if old_d.get(sub) != new_d.get(sub):
                    changes.append(FieldChange(f"{key}.{sub}", old_d.get(sub), new_d.get(sub)))
            continue
        if _both(old, new, list) and (key in ITEM_LISTS or (_is_scalar_list(old or []) and _is_scalar_list(new or []))):
            old_l, new_l = old or [], new or []
            changes.append(
                FieldChange(
                    key,
                    old,
                    new,
                    added=[v for v in new_l if v not in old_l],
                    removed=[v for v in old_l if v not in new_l],
                )
            )
            continue
        changes.append(FieldChange(key, old, new))
    return changes


@dataclass
class MergeResult:
    merged: dict[str, Any]
    conflicts: list[str]

    @property
    def clean(self) -> bool:
        return not self.conflicts


def merge3(base: dict[str, Any], head: dict[str, Any], proposed: dict[str, Any], *, _prefix: str = "") -> MergeResult:
    """Replay a proposal made against ``base`` onto the current ``head``.

    A field takes the proposal's value when only the proposal changed it, the
    head's value when only the head did, and conflicts when both changed it to
    different things. Dict fields (``meaning``) merge key by key, so edits to
    different languages never conflict.
    """
    merged: dict[str, Any] = {}
    conflicts: list[str] = []
    for key in list(dict.fromkeys([*head, *proposed, *base])):
        b = base.get(key, _MISSING)
        h = head.get(key, _MISSING)
        p = proposed.get(key, _MISSING)
        if p == b:
            value = h
        elif h == b or h == p:
            value = p
        elif not _prefix and all(v is _MISSING or isinstance(v, dict) for v in (b, h, p)):
            inner = merge3(*(v if isinstance(v, dict) else {} for v in (b, h, p)), _prefix=f"{key}.")
            conflicts.extend(inner.conflicts)
            value = inner.merged
        else:
            conflicts.append(f"{_prefix}{key}")
            value = h
        if value is not _MISSING:
            merged[key] = value
    return MergeResult(merged, conflicts)
