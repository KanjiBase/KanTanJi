"""The Alembic migrations produce exactly the schema the models describe."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import MetaData, create_engine
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from kanjibase.db.base import Base

SERVER = Path(__file__).resolve().parents[2]  # backend/


def test_migrations_match_models(tmp_path):
    db = tmp_path / "migrated.sqlite"
    env = {**os.environ, "KANJIBASE_DATABASE_URL": f"sqlite+aiosqlite:///{db.as_posix()}"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-n", "kanjibase", "upgrade", "head"], cwd=SERVER, env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr

    # SQLite has no schemas: compare against a schema-less copy of the models.
    plain = MetaData()
    for table in Base.metadata.tables.values():
        table.to_metadata(plain, schema=None)
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": False})
        diff = compare_metadata(context, plain)
    engine.dispose()

    # Index names embed the schema ("ix_kb_..."), so the schema-less copy names
    # them differently; compare indexes by what they cover instead.
    def covered(op: str) -> set:
        return {(d[1].table.name, tuple(c.name for c in d[1].columns)) for d in diff if d[0] == op}

    assert covered("add_index") == covered("remove_index")
    assert not [d for d in diff if d[0] not in ("add_index", "remove_index")], diff
