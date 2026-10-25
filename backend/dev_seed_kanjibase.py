"""Load the sample course into a running KanjiBase — for development.

    python dev_seed_kanjibase.py --password <kanjibase admin password>
    python dev_seed_kanjibase.py --url http://localhost:3000/db/api/v1 --release dev-1

The real content arrives in KanjiBase from the KanTanJi sheets (see
``kanjibase/README.md``). Until then a fresh development stack has an empty
KanjiBase and therefore an empty library. This proposes, merges and releases
``kanjibase/data/samples/elementary-1-80.json`` — KanjiBase's own document
format, through its public API, as a person in its web UI would — after which
the app's next library sync (or ``python -m app.cli sync-library``) picks it up.

Does nothing if KanjiBase already has a course of the same name.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import httpx

from sample_content import SampleError, load_sample


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:3000/db/api/v1", help="KanjiBase API root")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", required=True, help="a KanjiBase admin's password")
    parser.add_argument("--release", default="dev-1", help="release tag to create")
    args = parser.parse_args()

    async with httpx.AsyncClient(base_url=args.url.rstrip("/"), timeout=60) as kb:
        login = await kb.post("/auth/login", json={"username": args.username, "password": args.password})
        if login.status_code != 200:
            print(f"Cannot sign in to KanjiBase as {args.username}: {login.text}", file=sys.stderr)
            return 1
        try:
            course = await load_sample(
                kb, {"Authorization": f"Bearer {login.json()['access_token']}"}, release=args.release
            )
        except SampleError as exc:
            print(exc, file=sys.stderr)
            return 1
    if course is None:
        print("KanjiBase already has the sample course; nothing to do.")
    else:
        print(f"Loaded the sample course into KanjiBase and tagged release {args.release}.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
