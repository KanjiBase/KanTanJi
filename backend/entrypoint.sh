#!/bin/sh
# Bring the schemas of the enabled parts up to date, then run the command.
# Seeding the mobile app's JSON data happens in its lifespan hook (idempotent).
set -e

echo "Waiting for the database..."
python - <<'PY'
import asyncio, sys
from common import db
from common.settings import get_server_settings

settings = get_server_settings()
urls = set()
if settings.serve_app:
    from app.core.config import get_settings
    urls.add(str(get_settings().database_url))
if settings.serve_data:
    from kanjibase.core.config import get_settings
    urls.add(get_settings().database_url)

async def wait():
    try:
        for url in urls:
            await db.wait_for(url)
    except Exception as exc:
        print(f"database unreachable: {exc}", file=sys.stderr)
        raise SystemExit(1)
    finally:
        await db.dispose_all()

asyncio.run(wait())
PY

serve() { python -c "from common.settings import get_server_settings as s; import sys; sys.exit(0 if getattr(s(), '$1') else 1)"; }

if serve serve_app; then
    echo "Running mobile app migrations..."
    alembic upgrade head
fi
if serve serve_data; then
    echo "Running data server migrations..."
    alembic -n kanjibase upgrade head
fi

exec "$@"
