#!/bin/sh
# Bring the schema up to date before serving. Seeding the JSON data happens in
# the app's lifespan hook, which is idempotent.
set -e

echo "Waiting for the database..."
python - <<'PY'
import asyncio, sys, time
from sqlalchemy import text
from app.db.session import get_engine

async def wait(timeout=60):
    deadline = time.monotonic() + timeout
    while True:
        try:
            async with get_engine().connect() as connection:
                await connection.execute(text("SELECT 1"))
            return
        except Exception as exc:
            if time.monotonic() > deadline:
                print(f"database unreachable: {exc}", file=sys.stderr)
                raise SystemExit(1)
            await asyncio.sleep(1)

asyncio.run(wait())
PY

echo "Running migrations..."
alembic upgrade head

exec "$@"
