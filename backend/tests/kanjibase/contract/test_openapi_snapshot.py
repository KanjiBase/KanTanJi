"""The published API surface: paths, parameters and schemas.

A renamed field, a dropped parameter or a removed route shows up here as a
diff. When a change is intended, rerun with ``KB_UPDATE_SNAPSHOTS=1`` and
commit the updated snapshot together with the change.
"""

from __future__ import annotations

from contract.helpers import match_snapshot


async def test_openapi_matches_snapshot(app):
    spec = app.openapi()
    # The version moves with every release; it is not part of the contract.
    spec["info"].pop("version", None)
    match_snapshot("openapi.json", spec)


async def test_operation_ids_are_unique(app):
    # Generated clients name their functions after these; a duplicate makes
    # one operation shadow another, and the spec invalid.
    ids = [
        operation["operationId"]
        for path in app.openapi()["paths"].values()
        for operation in path.values()
        if isinstance(operation, dict) and "operationId" in operation
    ]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    assert not duplicates, f"Duplicate operationIds: {duplicates}"
