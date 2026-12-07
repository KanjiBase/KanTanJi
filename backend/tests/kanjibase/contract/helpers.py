"""Assertions for the HTTP contract tests.

These tests talk to KanjiBase only through HTTP, so they keep passing while the
code behind the API is reorganised, and fail when what a client sees changes.
"""

from __future__ import annotations

import difflib
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

SNAPSHOTS = Path(__file__).parent / "snapshots"
UPDATE_SNAPSHOTS = os.environ.get("KB_UPDATE_SNAPSHOTS") == "1"

ANY = object()


def assert_shape(payload: Any, shape: dict[str, Any], where: str = "$") -> None:
    """Every key of ``shape`` is present with a value of the given type.

    A type may be a tuple of types, ``ANY``, or a nested dict (an object with
    its own shape). Extra keys are allowed: adding a field is not a break.
    """
    assert isinstance(payload, dict), f"{where}: expected an object, got {type(payload).__name__}"
    missing = sorted(set(shape) - set(payload))
    assert not missing, f"{where}: missing {missing}; got {sorted(payload)}"
    for key, expected in shape.items():
        value = payload[key]
        if expected is ANY:
            continue
        if isinstance(expected, dict):
            assert_shape(value, expected, f"{where}.{key}")
        else:
            assert isinstance(value, expected), f"{where}.{key}: expected {expected}, got {type(value).__name__} ({value!r})"


def assert_each(items: Any, shape: dict[str, Any], where: str = "$", *, non_empty: bool = True) -> None:
    assert isinstance(items, list), f"{where}: expected a list, got {type(items).__name__}"
    if non_empty:
        assert items, f"{where}: expected at least one item"
    for index, item in enumerate(items):
        assert_shape(item, shape, f"{where}[{index}]")


def assert_error(response, status: int) -> dict[str, Any]:
    """The status code and the error body every failing request carries."""
    assert response.status_code == status, f"expected {status}, got {response.status_code}: {response.text}"
    body = response.json()
    assert "detail" in body, body
    return body


_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?")
#: Keys whose values change on every run although the content is the same.
_VOLATILE_KEYS = {"etag", "digest", "access_token"}


def normalise(value: Any, names: dict[str, str]) -> Any:
    """Replace entity ids by readable names (``names``: id to name) and
    timestamps by ``<time>``, so a snapshot is the same on every run and the
    references between entries are still checked."""

    def text(s: str) -> str:
        s = _TIMESTAMP.sub("<time>", s)
        return _UUID.sub(lambda m: names.get(m.group(0), "<unknown id>"), s)

    if isinstance(value, dict):
        return {
            text(key): f"<{key}>" if key in _VOLATILE_KEYS else normalise(item, names) for key, item in value.items()
        }
    if isinstance(value, list):
        return [normalise(item, names) for item in value]
    if isinstance(value, str):
        return text(value)
    return value


async def entity_names(client) -> dict[str, str]:
    """``id -> "<type:key>"`` for every entity, read through the API."""
    names: dict[str, str] = {}
    for entity_type in ("kanji", "vocab", "collection", "asset"):
        body = (await client.get("/entities", params={"type": entity_type, "limit": 500})).json()
        for item in body["items"]:
            names[item["id"]] = f"<{entity_type}:{item['key']}>"
    return names


def match_snapshot(name: str, value: Any) -> None:
    """Compare with ``snapshots/<name>``; ``KB_UPDATE_SNAPSHOTS=1`` rewrites it.

    A missing snapshot fails rather than being created silently, so CI never
    accepts an unreviewed contract.
    """
    path = SNAPSHOTS / name
    actual = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if UPDATE_SNAPSHOTS:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8")
        return
    if not path.exists():
        pytest.fail(f"No snapshot {path.name}; run with KB_UPDATE_SNAPSHOTS=1 and review the new file.")
    expected = path.read_text(encoding="utf-8")
    if actual != expected:
        diff = "".join(
            difflib.unified_diff(
                expected.splitlines(keepends=True), actual.splitlines(keepends=True), f"{name} (committed)", f"{name} (now)", n=2
            )
        )
        pytest.fail(
            f"The API contract changed ({name}). If that is intended, rerun with KB_UPDATE_SNAPSHOTS=1 "
            f"and commit the snapshot.\n{diff[:6000]}"
        )
