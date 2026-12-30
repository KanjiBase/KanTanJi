# KanjiBase — KanTanJi data server

KanjiBase replaces the static generator in the old KanTanJi repository
(Google Sheets → GitHub Pages at <https://kanjibase.github.io/KanTanJi/>). It
stores kanji, words, orderings (kanji sequences split into sections, e.g. per textbook) and attached files in a database with full
history. Changes are reviewed before they go live, data quality is checked
continuously, and study packs are built on demand.

It runs inside the same server process as the mobile app API (`backend/`), or
on its own — environment switches decide. The two parts share infrastructure
(database engine, password hashing and tokens, model conventions in
`backend/common/`) but no models, routes or users. On one Postgres, KanjiBase
uses only its own `kb` schema.

```
backend/
  server.py        combined entry point: mobile API at /api/v1, data server at /db
  common/          shared infrastructure (db engines, security, settings switches, model conventions)
  app/             mobile app API
  kanjibase/       data server (package `kanjibase`); migrations in kanjibase/migrations
  tests/kanjibase/ data server tests; tests/test_server.py covers the combined server
kanjibase/
  web/             React + Vite UI, built to static files the server serves at /db/
  data/            bundled reference data (radicals, KANJIDIC2 / JmdictFurigana extracts, Anki strings, HanziWriter)
```

## Running

One `docker-compose.yml` at the repository root, two profiles:

| What | Command | URL |
|---|---|---|
| Data server only | `docker compose --profile data up --build` | <http://localhost:8000/db/> |
| Mobile app + data server | `docker compose --profile app up --build` | <http://localhost:8000/db/> (also :3000/db/), mobile web :3000 |

Both profiles run the same image with the same settings (a YAML anchor); they
differ only in `KANTANJI_SERVE_APP` and whether the mobile web frontend starts.
The switches can also be set by hand (e.g. `KANTANJI_SERVE_DATA=false` for the
mobile API alone):

| Variable | Default | Effect |
|---|---|---|
| `KANTANJI_SERVE_APP` | `true` | mobile app API at `/api/v1` |
| `KANTANJI_SERVE_DATA` | `true` | data server at `KANTANJI_DATA_ROOT` |
| `KANTANJI_DATA_ROOT` | `/db` | mount point (API `/db/api/v1`, UI `/db/`) |
| `KANJIBASE_DATABASE_URL` | the mobile `KANTANJI_DATABASE_URL` | same URL = one shared connection pool |
| `KANJIBASE_ADMIN_USERNAME` | `admin` | bootstrap admin account |
| `KANJIBASE_ADMIN_PASSWORD` | empty | its initial password; empty = no admin is created |
| `KANJIBASE_DOWNLOADS_PATH` | `data` | path of the public download links under the mount point |
| `KANJIBASE_PUBLISH_ENABLED` | `true` | keep the public downloads built |
| `KANJIBASE_PUBLISH_POLL_SECONDS` | `60` | how often to look for something to build |
| `KANJIBASE_PUBLISH_STALE_MINUTES` | `5` | a build silent for this long has died; also the wait before retrying a failed one |
| `KANJIBASE_PUBLISH_FILE_TIMEOUT_SECONDS` | `900` | time limit per file |
| `KANJIBASE_PUBLISH_RETRY_MINUTES` | `60` | how long after a build its failed files are tried again |
| `KANJIBASE_PUBLISH_FILE_MEMORY_MB` | `2560` | memory limit per file (Linux); keep it under the container's |
| `KANJIBASE_PUBLISH_MIN_COVERAGE` | `80` | percent of an ordering's kanji and words that need a meaning in a language before it is published in that language |
| `KANJIBASE_PRIMARY_LANGUAGE` | `cs` | language every entry needs a meaning in; sheets are written in it |
| `KANJIBASE_LANGUAGES` | `["cs","en","hr"]` | content languages (JSON list), offered by the editors in this order; must contain the primary one |

The container entrypoint migrates only the enabled parts (`alembic upgrade head`
for the app, `alembic -n kanjibase upgrade head` for the data server).

The admin works like Keycloak's `KEYCLOAK_ADMIN`: on start-up the account is
created from `KANJIBASE_ADMIN_USERNAME` / `KANJIBASE_ADMIN_PASSWORD` if it does
not exist yet. With Docker Compose, pass it on first start, e.g.
`KANJIBASE_ADMIN_PASSWORD=<something long> docker compose --profile data up`, or put it in
an `.env` file next to `docker-compose.yml`. No default password is shipped. The env password is only the initial one — change it under
*Change password* in the sidebar; restarts never overwrite it. Locked out:
`python -m kanjibase.cli reset-password admin`. Admins can also reset anyone's
password on the *People* page. Change `KANJIBASE_SECRET_KEY` (and the admin
password) before the server is reachable by anyone else.

### Local development

```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # bin/ on Linux/macOS
export KANTANJI_SERVE_APP=false                                              # data server only (the app needs Postgres)
export KANJIBASE_DATABASE_URL=sqlite+aiosqlite:///./dev.sqlite               # or a postgresql+asyncpg URL
export KANJIBASE_ADMIN_PASSWORD=admin1234                                    # creates the admin on first start
alembic -n kanjibase upgrade head
uvicorn server:app --reload --port 8000

cd ../kanjibase/web && npm install && npm run dev   # http://localhost:5173/db/, proxies /db/api to :8000
```

All data-server settings use the `KANJIBASE_` prefix; see `backend/kanjibase/core/config.py`.

## How data flows

* **Everything is a proposal.** Edits in the UI, sheet imports and automatic
  fixes all open a proposal. Anyone can open one, including visitors who are not
  signed in; those are grouped by a per-browser token and an optional name.
  Reviewers and admins merge or reject proposals, whole or change by change, one
  at a time or in bulk.
* **History is append-only.** Each merge creates a revision that stores the full
  new version of every changed entry. The UI shows the history and blame of any
  entry, and any past state can be rebuilt (`ContentRepository.state_at`).
  Releases tag a revision, and the download catalogue serves the latest release.
* **Conflicts work like a three-way merge.** A proposal remembers what it was
  based on. If someone else merged changes to *other* fields of the same entry
  in the meantime, the proposal is rebased automatically. Meanings merge per
  language: a Czech and an English edit of the same kanji both go in. If both
  changed the same field (or the same language), the reviewer picks which value wins.
* **Texts are stored per language.** An entry's own row holds what does not
  depend on language (characters, readings, structure); its text in each
  language (meaning, example translations, notes, names) is a *translation*
  entity of its own, with its own history. The API, checks and generators see
  the entry composed of both (`kanjibase/domain/translations.py`), so the
  format clients read is unchanged.
* **Filling gaps per language.** An entry exists in a language only once its
  essential text is there (a kanji's or word's meaning, an ordering's name, a
  file's title). The **Translations** page (`/db/translations`) shows how
  complete each language is (all entries, or one ordering) and lists entries
  whose text in the chosen language is *missing* (another language has text for
  a part this one lacks; no language is the reference), *outdated* (the entry's
  Japanese side — word, readings, example sentences, notes, lessons — changed
  after the text was written), or has *left-over* texts (an example sentence
  the entry no longer has). Anyone can type the missing texts, no account
  needed; they go out as one proposal of `entity_type: "translation"` changes,
  one per entry and language. Ticking "still correct" re-confirms an outdated
  text. API: `GET /translations/coverage`, `GET /translations/gaps?lang=…`,
  `GET /translations/entries/{id}`.
* **Reviewers per language.** An admin can give a contributor review languages
  (People page, or `PATCH /users/{id}` with `review_languages`). They may merge,
  reject or send back proposals that change nothing but texts in those languages
  — translation changes, or entry edits that only touch those meanings. Anything
  else still needs a reviewer.
* **Mirror to git.** `python -m kanjibase.cli export ./mirror` writes one JSON
  file per entry, which gives diff-friendly backups to commit on a schedule.
  Entries hold their primary-language text; every stored translation (notes,
  examples, names in each language) is written to `translation/` as well.
  `GET /db/api/v1/export` returns the same data as a single document, with the
  translations under `translation`.

### Moving older data to per-language storage

Entries written before texts were stored per language still hold their text
in their own row. They read the same and are split by their next merged edit;
to split all of them at once (one revision, no content change):

```bash
python -m kanjibase.cli split-translations --dry-run   # report: counts per type and language, entries it would not split
python -m kanjibase.cli split-translations             # do it
```

An entry the split would change (for example an invalid document) is listed and
left alone: fix it through a proposal and run the command again. Running it
twice does nothing. Take a backup first, and try it on a copy of the live database.

## Input: sheets

The old row format is fully supported (`backend/kanjibase/importers/sheet_rows.py`):

* key/value cell pairs;
* trailing-dash importance (`tango-`, `kanji-`, `setto-`);
* `[md]` notes;
* `onyomi` / `kunyomi` lists, `raberu` labels, `tsukaikata` examples;
* `ID` / `setto` / `subid` / `junban` / `IDS` course rows;
* words written without kanji: `tango | あっさり | imi | lehce` needs no `kanji`
  key, and `anchor | 味 | tango | あっさり | imi | lehce` makes the word travel
  with 味. Kana spelling under a `kanji` key stays as written and is flagged by
  `vocab.kanji_absent`, because it is usually a typo.

Problems are reported per row instead of being printed and ignored.

* **UI:** *Import sheets*. Upload CSV files (one per sheet) or the old JSON row
  dumps, preview what would change and what the checks say, then open a proposal.
* **CLI:**
  * CSV files: `python -m kanjibase.cli import sheets/*.csv --merge-as admin`
  * Google Drive: `python -m kanjibase.cli import-sheets --merge-as admin`. It
    needs `KANJIBASE_GOOGLE_SERVICE` (the service-account JSON) and
    `KANJIBASE_GOOGLE_FOLDER`. The old `GOOGLE_SERVICE` / `FOLDER_ID` names work
    too.
* **Modes:**
  * `merge` adds and updates.
  * `mirror` also deletes what the sheet no longer contains, including kana
    words added in the UI.
* **Fields the sheet does not own survive a re-import:** English meanings,
  radical overrides, attached files, and each word's Anki ID.

## Checks

Checks are rules in `backend/kanjibase/checks/rules/`. Each one has a title, a
description and often an automatic fix. They run in four places:

* live while editing;
* on every proposal, which shows the issues it introduces, fixes and leaves;
* on import previews;
* across all data on the *Data health* page. A reviewer can mark a finding as
  intended, for example a proper noun written with a capital letter.

One click on *Data health* turns every safe fix into a single proposal, narrowed
by the current check and severity filters. Fixes that are judgement calls, such
as picking one of several dictionary readings, are left out and can still be
selected by hand. Findings marked as intended and entries that already have an
open proposal are skipped. Fixes go through review like any other change.

What they cover:

* **Readings and furigana:**
  * broken markup;
  * kanji left without a reading. The fix fills in the reading from
    JmdictFurigana and never creates a duplicate;
  * readings that JMdict or KANJIDIC2 do not know;
  * on'yomi or kun'yomi written in the wrong script;
  * malformed `・`.
* **Labels:** an irregular reading (a `<group><reading>` or a jukujikun in the
  dictionary) without the `fukisokuna` label; unknown labels.
* **Duplicates:**
  * the same word listed twice under a kanji, or under several kanji;
  * the same kanji defined twice;
  * different words with the same translation (電車 and 列車 both "vlak"), which
    makes ambiguous Anki cards.
* **Formatting:** meanings that start with a capital letter (for words, only
  when all or all but one words under a kanji do, and at least two; a lone
  capitalised word is likely a name or a place), stray whitespace, mixed
  bracket widths.
* **Structure:**
  * a kanji with no words (neither written with it nor anchored to it);
  * a word that does not contain its kanji;
  * a word under an undefined kanji;
  * a section of an ordering listing an undefined kanji;
  * a kanji repeated across sections;
  * sections with the same order number.
* **Files:** licence not cleared; attached to a missing entry.

### Reference data

The radical of each kanji is assigned automatically from KANJIDIC2. All
reference data is kept in the repository as compact gzipped JSON in
`data/external`, so nothing is downloaded at build or run time:

| File | Source | Licence |
|---|---|---|
| `kanjidic.json.gz` | KANJIDIC2 (EDRDG) | CC BY-SA 4.0 |
| `jmdict-furigana.json.gz` | JmdictFurigana (Doublevil), from JMdict | CC BY-SA 4.0 |
| `hanzi-writer-ja.json.gz` | hanzi-writer-data-ja (mnako), from AnimCJK — stroke order for 3,821 characters | Arphic Public License, text in `data/external/licenses/` |
| `tags-genki.json.gz` | `data/genki.csv` (Genki I + II vocabulary, lessons 0–23) | — |
| `tags-jlpt.json.gz` | JLPT N5–N1: Jonathan Waller's lists (tanos.co.uk) via open-anki-jlpt-decks; kanji levels from kanji-data | CC BY / MIT |
| `tags-wanikani.json.gz` | WaniKani levels: kanji from kanji-data; vocabulary from the WaniKani API (token) | MIT (kanji); vocabulary not redistributable — do not commit an extract built with a token |

The old KanTanJi repository pulled the stroke data in as a git submodule; here
it is compiled into one file instead (built from upstream commit `d0cd248`,
2025-10-13). To refresh any of them, run
`python -m kanjibase.cli reference build` — it downloads the sources (or takes
local copies via `--kanjidic`, `--furigana`, `--strokes <checkout>`). The
dictionary attribution is shown in the UI and in exports.

### Source tags: Genki, JLPT, WaniKani

Kanji and words carry `tags`: managed ones filled from the lists above —
`genki:L00`…`genki:L23`, `jlpt:N5`…`jlpt:N1`, `wk:1`…`wk:60` — plus any
free tags typed in the editor. Words match a list by spelling *and* reading,
so 時 (じ) and 時 (とき) never share tags. Tagging only ever adds: tags are not
sheet-owned (re-imports keep them), and managed tags the lists stop supporting
are reported by the `tags.stale` check, never removed. A namespace whose list
is not installed is left alone.

`data/genki.csv` is `reading,spelling,English,lesson[,Czech[,kanji spelling]]`.
The Czech column is filled for the words the import creates. The kanji
spelling column is for words Genki writes in kana (`やせる` -> `痩せる`): such
a word is matched under that spelling too, and is created under its kanji when
one has an entry — otherwise it stays a kana word. Kanji a word needs are
added first like any other kanji (a sheet import); without one the word is
skipped, or kept in kana.

A word goes under the first of its kanji that has no words yet, else the first
that has an entry, so a kanji added for a Genki word gets it (大丈夫 -> 丈).

```bash
# compile the lists (WANIKANI_API_TOKEN adds WaniKani vocabulary)
python -m kanjibase.cli reference tags --genki ../data/genki.csv --jlpt --wanikani
# create the Genki words the database lacks; the report also names words other
# lists place in Genki that genki.csv is missing
python -m kanjibase.cli import-genki ../data/genki.csv --dry-run --report genki-report.csv
python -m kanjibase.cli import-genki ../data/genki.csv [--allow-orphans] --merge-as <reviewer>
# re-place words an earlier run created after revision REV (the last one before
# it): move them to the kanji this run would pick, delete copies of words that
# were there before; their meanings, tags and edits are kept
python -m kanjibase.cli import-genki ../data/genki.csv --repair-since REV --dry-run --report repair.csv
# tag everything already there (idempotent; second run changes nothing)
python -m kanjibase.cli backfill-tags --dry-run --verbose
python -m kanjibase.cli backfill-tags --merge-as <reviewer>
```

From then on every sheet import tags what it creates or updates, and the
`tags.missing` check (with a safe fix) catches entries added in the editor.

**Listing by tag.** The *Kanji* page has a tag filter (a Genki lesson, a JLPT
level, a WaniKani level, or a whole list): it lists the matching words in
lesson / level order, kana words included. Tag chips on kanji and words link
to the same list. API: `GET /db/api/v1/entities?type=vocab&tag=genki:L04` —
`tag` is a whole tag (case-insensitive) or a namespace (`genki`), and combines
with `q`.

## Output: packs

The packs are built by `backend/kanjibase/generators/`:

* **Anki (.apkg)** keeps the old note type, field and template IDs, and note
  GUIDs, so importing an updated deck keeps everyone's review history. The
  card templates, stroke-order practice and tap-to-reveal furigana are ported
  verbatim.
* **PDF** and **HTML** study sheets, with words grouped as learnable now, later
  in the section, or later in the ordering.
* **JSON** in the mobile app's deck format, and **LivelyKanji** JSON.

### Options

* language (`language`, one of `KANJIBASE_LANGUAGES`). A pack is in one
  language only: a kanji or word without a meaning in it is left out, an ordering
  without a name in it has no pack, and a note, example translation, section
  name or radical meaning missing in it is left out rather than taken from
  another language. The fixed texts (headings, word labels, Anki instructions)
  and radical meanings exist for every configured language
  (`generators/kanji_page.py`, `generators/sheet.py`,
  `kanjibase/data/i18n/generators.json`, `kanjibase/data/radicals/`). The mobile
  app's library is the exception: it carries every language;
* furigana shown, hidden or left out;
* word importance cut-off;
* kana words (`kana`): `anchored` lists them under their anchor kanji and leaves
  out those with no anchor; `first` and `last` gather every kana word, whatever
  its anchor, into one block at the start or end. The mobile app's library and
  public downloads always use `anchored`;
* kanji cards on or off;
* reverse cards;
* stroke order;
* examples, notes and attached files (attached files only with a cleared
  licence);
* one or two columns.

The *Build a pack* page shows a live summary (kanji, words, card count). Builds
run as jobs, and identical requests share one build. By default jobs run inside
the web process; set `KANJIBASE_INLINE_JOBS=false` and run
`python -m kanjibase.cli worker` to move them to a separate worker.

PDF rendering needs Pango, which the Docker image includes. On Windows without
GTK the PDF format fails with a clear error.

Stroke-order data for the Anki cards is bundled (see *Reference data*), so
local and Docker builds work offline.

## Public downloads

Every published ordering and section is built ahead of time and served from
permanent links, without an account. Asking for a link never starts a build:

```
/db/data/{language}/{ordering}/{format}                  whole ordering
/db/data/{language}/{ordering}/{section}/{format}        one section
/db/data/{language}/{ordering}/{section}/html/{kanji}    one kanji's page
/db/data/{language}/{ordering}/html/{kanji}              the same, whole ordering
```

Each ordering is published separately in every configured language (`cs`, `en`,
`hr`, …), with the same slugs, and the files hold only that language's texts
(see "Options" above). An ordering is published in a language once it has a name
there and at least `KANJIBASE_PUBLISH_MIN_COVERAGE` percent of its kanji and words
have a meaning in it; a section needs a name too. Below that the Downloads page
shows how far the ordering is and links to the Translations page, and reviewers
see every ordering a language still lacks, and why, in the generation panel
(`GET /publishing` → `current.coverage`). `GET /catalog?language=hr` lists the
orderings in one language.

| Format | File |
|---|---|
| `anki` | Anki deck, words of importance up to 1 |
| `anki-advanced` | Anki deck, all words |
| `pdf` | study sheet, sections only |
| `html` | index of the kanji pages; `html/order.json` lists them for other apps |
| `json` | KanTanJi app deck |
| `lively` | LivelyKanji |

`{ordering}` and `{section}` are slugs, set in the ordering editor. Without one the
slug follows the name, so renaming would move the link: after installing, run
`python -m kanjibase.cli backfill-slugs --merge-as admin` once to store them
(sheet imports then keep section slugs by section key). Changing a slug changes
the link, and old slugs do not redirect.

The server keeps the files matching the **latest release**, or the latest data
while there is no release; a background loop compares the two every minute. Links
keep serving the previous files until the new set is complete, and then switch in
one step. On empty storage they answer `503` until the first build is done.

Files live in `published/files/{hash}/` in the storage directory, named by a hash of
their options and the data that goes into them. So a merge rebuilds only the files
it changes, a slug change rebuilds nothing, and a build interrupted by a restart
continues where it stopped. Unchanged files keep their `ETag`. The hash cannot see
generator code: raise `GENERATOR_VERSION` in `services/publishing.py` when output
changes, or bundled reference data does. `python -m kanjibase.cli publish` builds
right away.

Each file is built by a process of its own (`services/publish_file.py`), at low
priority and within a time and memory limit.

**Links do not go down during builds or deploys.** What a link serves during a
rebuild is the previous version, and the new one replaces it in one step:

* a file that fails or exceeds its limits keeps its previous version, and the
  failure is logged and kept in the manifest; it is retried after an hour or with
  *Generate now*. Without a previous version its link is missing until a build
  succeeds. If nothing could be built, the previous publication simply stays;
* the publication being replaced is kept for one more round, so requests under way
  find their files, and a file lost from the current one is served from it;
* files store the response policy they were built for, so a deploy that changes
  `PAGE_POLICY` cannot break pages already published. Changing it rebuilds the
  pages. `DEFAULT_PAGE_POLICY` must never change.

Only the very first build has nothing to fall back on, and a changed slug is a new
link on purpose.

The Downloads page shows the state of all this. Everyone sees how far a build is.
Reviewers and admins also get:

* **Generate now**: builds what changed or failed, reusing the rest;
* **Rebuild everything**: builds every file again, about 25 minutes, with links
  working until it is done;
* **Details**: every file of the build and what happened to it.

Admins can also **Create release**, which tags the current data and starts the
build. Merged changes reach downloads and the mobile app only this way.
`GET /db/api/v1/publishing` returns the same state (error messages for reviewers
only), and `POST /db/api/v1/publishing/build` with `{"force": true}` or `{}`
requests a build (reviewers, `409` while one runs).

Kanji pages can be embedded in an iframe, and report their height to
`https://elf.phil.muni.cz` as the old pages did. They share a host with the web UI,
so they are served with a policy that forbids inline scripts (`PAGE_POLICY` in
`services/publish_file.py`): anything a page does belongs in `PAGE_JS` in `generators/kanji_page.py`, never in an inline `<script>` or
an `on...=` attribute.

## The mobile app's library

The mobile backend syncs its shared library from here
(`backend/app/services/library_sync.py`, `python -m app.cli sync-library`):

* `GET /db/api/v1/catalog` — which courses are published, and the latest release;
* `GET /db/api/v1/catalog/collections/{collection_id}/app.json` — one course for the
  app, **from the latest release**: lessons, every kanji and word **with its id**,
  every language's meaning, labels and each word's importance level. Names, notes and
  examples come per language too, only in the languages that have them, and `coverage`
  lists every language with how much of the course has a meaning in it. It carries an
  `ETag` per revision, so an unchanged course costs a 304.

The ids are what matter to the app. It keys its own word rows on them, so editing a
word here updates it in place there, rather than replacing it, which would drop it
from every learner's custom deck. Only releases reach the app, so tag one when a
batch of changes is ready.

`GET /db/api/v1/catalog/decks/{collection_id}/{lesson_key}.json` still returns the
older id-less deck format, for anything that imports deck files.

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest              # SQLite by default (data server + combined server)
python -m pytest --cov                                      # with coverage; fails below the floor in pyproject.toml
KANJIBASE_TEST_DATABASE_URL=postgresql+asyncpg://... pytest # against Postgres (schema kb built once, emptied per test)
KB_UPDATE_SNAPSHOTS=1 python -m pytest tests/kanjibase/contract  # rewrite contract snapshots after an intended change
cd kanjibase/web && npm test && npm run typecheck
```

A throwaway Postgres for the second line:
`docker run -d --rm --name kb-test-pg -e POSTGRES_PASSWORD=kbtest -e POSTGRES_DB=kb_test -p 127.0.0.1:55432:5432 postgres:16-alpine`
with `KANJIBASE_TEST_DATABASE_URL=postgresql+asyncpg://postgres:kbtest@127.0.0.1:55432/kb_test`.

CI (`.github/workflows/ci.yml`) runs the backend suite on SQLite with coverage and
on Postgres, plus the web typecheck and vitest, on every push and pull request.

### Contract tests

`backend/tests/kanjibase/contract/` tests the API only through HTTP, never by
importing `kanjibase`, so they keep passing while the code behind the API is
reorganised and fail when what a client sees changes:

* `routes.py` lists every route with who may call it; `test_route_inventory`
  fails on a route that is not listed, `test_permissions` calls each route as
  nobody, a guest, a contributor, a reviewer and an admin;
* `test_*_contract.py` pin status codes, response shapes and behaviour per area;
* `snapshots/openapi.json` pins the request schemas of every route;
* `snapshots/{export,catalog,app-library,mobile-decks}.json` pin, byte for byte,
  what KanTanJi's library sync and other consumers read (ids and times replaced
  by readable placeholders).

A snapshot diff is either a regression or an intended change; in the second
case rerun with `KB_UPDATE_SNAPSHOTS=1`, review the diff and commit it with the
change. A change to the export/catalog snapshots is a change to KanTanJi's
input: update `app/services/library_sync.py` and `library_sync_test.py` too.

The backend tests cover:

* the parser, on the old repository's own fixtures;
* furigana handling and diff/merge;
* every check rule;
* the full proposal workflow over HTTP: anonymous proposals, rebase, conflict
  resolution, partial merge, bulk actions, rate limits;
* imports and re-imports;
* autofix and suppression;
* generators, including importing the `.apkg` back into Anki;
* migration drift;
* the HTTP contract of every route (see above).
