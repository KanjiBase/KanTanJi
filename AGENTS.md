# AGENTS.md

Guidelines for anyone:

- [README.md](README.md) — the KanTanJi app: how it works, commands, layout, limitations
- [kanjibase/README.md](kanjibase/README.md) — the KanjiBase data server: data flow, imports,
  checks, packs, publishing
- [PRINCIPLES.md](PRINCIPLES.md) — product rules that must stay true
- [ROADMAP.md](ROADMAP.md) — development priorities; follow its edit rules when ticking items

## Two apps in one repository

| | **KanTanJi** — learning platform | **KanjiBase** — kanji database |
| --- | --- | --- |
| Purpose | Learners practise, read, join classes, grow a garden | The reviewed source of kanji, words and courses (orderings) |
| Backend | `backend/app/` (package `app`), API at `/api/v1` | `backend/kanjibase/` (package `kanjibase`), API at `/db/api/v1` |
| Frontend | `frontend/` — Expo / React Native + web | `kanjibase/web/` — React + Vite, served at `/db/` |
| Data | `data/` — seed and test fixtures | `kanjibase/data/` — bundled reference data (radicals, KANJIDIC2, …) |
| Migrations | `backend/alembic/` → `alembic upgrade head` | `backend/kanjibase/migrations/` → `alembic -n kanjibase upgrade head` |
| DB schema | default schema | its own `kb` schema |
| Settings | `KANTANJI_*` | `KANJIBASE_*` (`backend/kanjibase/core/config.py`) |
| CLI | `python -m app.cli` | `python -m kanjibase.cli` |
| Tests | script suites `backend/*_test.py`, `frontend` `check:*` | pytest `backend/tests/kanjibase/`, `kanjibase/web` vitest |

Shared, owned by neither: `backend/common/` (DB engines, password hashing and tokens, settings
switches, model conventions) and `backend/server.py` (one process, mounts both;
`KANTANJI_SERVE_APP` / `KANTANJI_SERVE_DATA` switch each part on or off).

**How they relate.** KanjiBase is where the kanji data is maintained: every edit, sheet import
and autofix is a reviewed proposal with append-only history. It can also generate standalone
study assets (PDF, Anki, HTML, JSON packs). KanTanJi is the long-term main learning platform: its
shared library is **synced from KanjiBase** (`backend/app/services/library_sync.py`,
`kanjibase_latest.py`), and users can additionally import their own decks.

Rules for the boundary:

- The dependency is one-way: `app` may depend on `kanjibase`, never the reverse. KanTanJi reads
  KanjiBase through its API / export and reuses KanjiBase's own domain and generator code to
  build the library (`kanjibase_latest.py`) rather than re-implementing it.
- KanTanJi never writes KanjiBase content directly; content changes go through KanjiBase
  proposals.
- `common/` knows nothing about either app's models or routes. If code is needed by only one app,
  it lives in that app.
- No shared models, routes or users. The two apps have separate accounts and roles.
- Kanji content is fixed in KanjiBase, not patched in the KanTanJi library (it would be
  overwritten by the next sync, and violates "one source of content").
- A change to KanjiBase's export / catalog format is a change to KanTanJi's input: update the sync
  and `library_sync_test.py` in the same change.
- Decide which app a task belongs to before writing code. If it is unclear, ask.

## Running

```bash
docker compose --profile data up --build   # KanjiBase only      -> http://localhost:8000/db/
docker compose --profile app  up --build   # KanTanJi + KanjiBase -> app :3000, data :8000/db/
# the same with live reload -> app :8081
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile app up --build --watch
```

Without Docker, see "Running without Docker" in [README.md](README.md) (KanTanJi, needs Postgres)
and "Local development" in [kanjibase/README.md](kanjibase/README.md) (KanjiBase, SQLite is fine).
Load the sample course into a dev KanjiBase with `python dev_seed_kanjibase.py`.

## Development

Both apps:

- Backend layering is strict: routes -> services -> repositories. SQL lives in repositories.
  Routes and schemas never receive ORM objects; convert to pydantic models.
- Schema change: edit the models, autogenerate a revision **for the right app** (`alembic` vs
  `alembic -n kanjibase`), **review the generated migration by hand**, upgrade, then check drift.
- Permissions are enforced on the server. Hiding a button is not access control.
- Secrets never in git; config only through env vars.

KanTanJi:

- New exercise type: a module in `backend/app/exercises/` and its twin in `frontend/src/exercises/`,
  a line in each registry, and cases in `data/exercise-fixtures.json`. Nothing else may branch on an
  exercise's key: declare what differs on the exercise (see README "Extending the app").
- Grading, furigana and garden rules exist in Python and TypeScript. Change one, change both, and
  extend the shared fixtures in `data/` (`grading-fixtures.json`, `care-fixtures.json`, …).
- UI strings go in `frontend/src/i18n/en.ts` and `cs.ts` (typed — missing keys fail typecheck).
  Never hard-code user-facing text.
- Routes and menu live only in `frontend/src/navigation/routes.ts` (`requiresAuth`, `roles`,
  `requiresOnline`).
- npm: run from one OS (Windows/PowerShell here). Update Expo deps with `npx expo install --fix`.

KanjiBase:

- Every content change goes through a proposal (UI, import, autofix). Don't add write paths that
  bypass review or history; history is append-only.
- Data-quality rules are checks in `backend/kanjibase/checks/rules/`, each with title,
  description and, where safe, an autofix.
- Sheet imports must keep fields the sheet does not own (English meanings, radical overrides,
  files, Anki IDs).
- Study-pack output lives in `backend/kanjibase/generators/`.

## Fix the root cause, not the symptom

- Before changing code, reproduce the problem and explain *why* it happens. Write that down in the
  PR/commit, not in a code comment.
- Fix it where the wrong behaviour originates (the service, the parser, the data — or KanjiBase
  rather than the synced KanTanJi copy), not where it shows up (the screen, one caller).
- No band-aids: no special-casing one input, no `try/except: pass`, no `?? fallback` that hides a
  bad value, no retry/sleep to dodge a race, no weakening or deleting a test to make it pass.
- If the same bug can exist elsewhere (e.g. the TS port of a Python rule), fix it everywhere.
- If a real fix is too large for the current task, stop and say so; propose the fix instead of
  shipping a workaround. A deliberate temporary workaround needs an issue or a ROADMAP line.

## Tests over comments

- Behaviour is documented by tests. A rule that matters ("answer key never reaches a student",
  "½ point when one character off", "a merge creates a revision") must have a test that fails if
  it breaks.
- Every bug fix comes with a test that fails before the fix and passes after.
- Comments only explain *why* something non-obvious is done (a constraint, a trap). Don't narrate
  what the code does, don't leave changelog-style or "fixed X" comments, don't comment out code —
  delete it; git remembers.
- Prefer clear names and small functions over explanatory comments.

## Testing

Target — new tests go here:

- **Backend: pytest** under `backend/tests/` (KanjiBase already there; port KanTanJi script
  suites to pytest when you touch an area). Run with `cd backend && python -m pytest`.
- **Frontends: Playwright** end-to-end for user flows of both UIs (KanTanJi: login, practice,
  reader, classes; KanjiBase: propose, review, merge). Unit-level checks stay as they are
  (KanTanJi `check:*` scripts, KanjiBase vitest).
- CI on GitHub Actions (`.github/workflows/ci.yml`) runs both apps' tests and typechecks on every push
  and PR; KanjiBase runs on SQLite (with a coverage floor) and on Postgres.
- KanjiBase API contract: `backend/tests/kanjibase/contract/` (HTTP only, snapshots). A new route
  goes into `contract/routes.py` with who may call it.

Current commands:

```bash
# KanjiBase (+ combined server) — SQLite by default
cd backend && python -m pytest
KANJIBASE_TEST_DATABASE_URL=postgresql+asyncpg://... python -m pytest   # against Postgres
cd kanjibase/web && npm test && npm run typecheck

# KanTanJi backend — give it its own database (kantanji_test), see README "Tests"
cd backend
python smoke_test.py            # furigana, grading, JWT, deck I/O, garden, reader
python teaching_test.py         # roles, classes, tests, homework
python sync_test.py             # offline sync
python stats_test.py            # statistics
python library_sync_test.py     # the library synced from KanjiBase
python live_check.py http://localhost:3000 && python live_teaching_check.py http://localhost:3000

# KanTanJi frontend
cd frontend
npm run typecheck
npm run check:offline           # all device-side checks; some need the stack up (see README)
```

## Verification before calling work done

1. Typecheck passes for every frontend touched (`frontend/`, `kanjibase/web/`).
2. Relevant tests pass for every app touched; a change crossing the boundary runs both sides,
   including `library_sync_test.py`. New behaviour or a fixed bug has a test. Say which commands
   you ran and their result.
3. Migrations: upgrade on a fresh DB for the app you changed, and no model/schema drift.
4. UI changes: run the app and check the flow — KanTanJi in EN and CS, light and dark, desktop
   and narrow width; KanjiBase at `/db/`.
5. If something could not be run (no DB, no device), say so explicitly. Don't claim it works.

## Do

- Keep changes small and scoped to one app and one concern per commit/PR where possible.
- Read the surrounding code and reuse existing helpers before adding new ones.
- Update the README of the app you changed when behaviour, commands or config change.
- Check PRINCIPLES.md when a change affects the learning flow, furigana or content.
- Treat the live KanjiBase database as the home of user edits: data fixes are additive and
  report-first (dry run, list conflicts), never a blind overwrite or re-import.

## Don't

- Don't commit secrets, `.env`, database dumps (`*.dump`), backups (`*.tgz`) or generated dirs
  (`frontend/android`, `frontend/ios`, `dist`).
- Don't run `npm audit fix --force` in `frontend/` (it downgrades Expo).
- Don't edit an already-applied migration of either app; add a new one.
- Don't import `app` from `kanjibase` or `common/`, or put app-specific code in `common/`.
- Don't let the answer key (`expected_text`, `is_correct`, readings) reach a student response.
- Don't grant KanTanJi admin through any API path; only `python -m app.cli set-role`.
- Don't push to `main`, force-push shared branches, or skip hooks unless asked.
- Don't expose seeded demo passwords, `KANJIBASE_ADMIN_PASSWORD` or dev secrets beyond localhost.
