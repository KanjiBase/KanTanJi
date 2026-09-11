# Kantanji

A Japanese vocabulary trainer with a reader, a deck builder and a garden to grow while you study.

- **Backend** — Python + FastAPI, PostgreSQL via SQLAlchemy 2 (async) and Alembic
- **Frontend** — React Native (Expo SDK 57) running as a web app *and* on iOS/Android from the
  same source
- **Auth** — JSON Web Tokens (HS256)
- **Deployment** — Docker Compose, ready for localhost

---

## What it does

### Practice modes

| Mode | You see | You answer | Scoring |
| ---- | ------- | ---------- | ------- |
| **Word → meaning** | 一年生 (with furigana) | pick 1 of 4 meanings | 1 point |
| **Word → reading** | 一年生 (no furigana) | type いちねんせい | 1 point, or **½ point if you are one character off** |

Typed answers are aligned against the correct reading, so the exact characters you got wrong are
highlighted — and so are the ones you left out. You can type romaji (`ichinensei`) and it is
transliterated to kana as you go, so no Japanese IME is needed.

### Reader

Paste any Japanese text. It is scanned against the vocabulary in your library, always taking the
longest match, so 一年生 is read いちねんせい rather than 一 + 年 + 生. **Furigana is hidden until
you tap a word**, which makes the page a self-test rather than a crutch — and the line above each
word is reserved either way, so revealing a reading never reflows the paragraph.

Words the library does not know fall back to per-character readings from the kanji table; kanji it
has never seen are greyed out. A summary lists every kanji in the text with its on/kun readings and
how often it occurs.

### Custom decks

Assemble a deck out of an existing one by picking **whole kanji**, **individual words**, or any mix
of the two. Selections are stored as references, not copies, so a deck stays a few hundred bytes and
cannot drift from its source.

### The garden

Every point pays **10 bamboo** (so a half point pays 5). Spend it in the plant shop on an 8×8
garden: plants, water features and decorations. Digging something up refunds half its price.

---

## Quick start (Docker — recommended)

```bash
docker compose up --build
```

Then open **http://localhost:3000**. The backend waits for Postgres, runs `alembic upgrade head`,
imports `data/` into the empty database, and starts serving.

| Service  | URL                        | Notes                                   |
| -------- | -------------------------- | --------------------------------------- |
| Web app  | http://localhost:3000      | nginx serving the static Expo web build |
| API      | http://localhost:8000      | FastAPI                                 |
| API docs | http://localhost:8000/docs | Swagger UI, with a JWT "Authorize" box  |
| Postgres | localhost:5432             | `kantanji` / `kantanji` / db `kantanji` |

nginx proxies `/api/` to the backend container, so the browser talks to a single origin and no CORS
configuration is needed.

Sign in with the seeded demo account — **`demo` / `demo1234`** — or use *Continue as guest*.

Stop with `Ctrl+C`, or `docker compose down`. Data survives restarts in the `kantanji-pgdata`
volume; use `docker compose down -v` to start from scratch.

---

## Running without Docker (development)

Requires **Python 3.11+**, **Node 22.13+** and a PostgreSQL you can reach.

### 1. Database

```bash
docker run -d --name kantanji-pg -p 5432:5432 \
  -e POSTGRES_USER=kantanji -e POSTGRES_PASSWORD=kantanji -e POSTGRES_DB=kantanji \
  postgres:17-alpine
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

alembic upgrade head              # create the schema
python -m app.cli seed            # import data/ (also happens on start-up)
uvicorn app.main:app --reload --port 8000
```

Check it: http://localhost:8000/docs

### 3. Frontend

```bash
cd frontend
npm install
npm run web        # browser at http://localhost:8081
```

The frontend figures out where the API lives on its own:

| Where it runs             | API base URL it uses                    |
| ------------------------- | --------------------------------------- |
| `npm run web` (port 8081) | `http://localhost:8000`                 |
| Served by nginx (Docker)  | same origin, proxied to the backend     |
| Expo Go on a phone        | `http://<your-dev-machine-LAN-IP>:8000` |

Override it with `EXPO_PUBLIC_API_URL=http://host:8000 npm run web`.

### Running on a phone

```bash
cd frontend
npm start          # scan the QR code with Expo Go
```

The LAN IP is taken from the Metro bundler URL, so no hard-coded address is needed — just run the
backend with `--host 0.0.0.0` and allow port 8000 through your firewall.

---

## Database

### Schema

```
users ──< decks ──< deck_kanji >── kanji
                        │
                        └──< vocab_items

decks ──< deck_selected_kanji >── kanji          custom-deck selections
decks ──< deck_selected_vocab >── vocab_items

users ──1 gardens ──< garden_tiles >── plants
```

`kanji` is global — one row per character with its readings. Vocabulary hangs off the
**deck/kanji pair** rather than off the kanji, because a different deck may teach the same kanji
with different words.

A deck is one of three kinds:

| Kind | Owns rows | Visible to | Created by |
| ---- | --------- | ---------- | ---------- |
| `library` | yes | everyone | seeding, or `python -m app.cli import` |
| `personal` | yes | its owner | `POST /decks/import` |
| `custom` | no — references another deck | its owner | the deck builder |

Deck ids in URLs are the **slug** for library decks (`Elementary_1-80`) and the **UUID** for
personal and custom ones, so library URLs stay readable and survive a re-seed.

### Migrations

```bash
cd backend
alembic upgrade head                              # apply
alembic revision --autogenerate -m "what changed" # after editing app/db/models.py
alembic check                                     # fail if models and schema drift apart
alembic downgrade base                            # tear down
```

`alembic/env.py` takes the URL from app settings, so credentials never live in a checked-in file.

---

## JSON import / export

The JSON files in `data/` are the *interchange format*, not the store. They seed an empty database
and can be round-tripped at any time. Because the original `tango` markup is stored verbatim, export
is lossless — exporting and re-importing reproduces the same rows.

### CLI (manages the shared library)

```bash
cd backend
python -m app.cli seed [--force]          # import everything in data/
python -m app.cli import <file.json>      # import one deck, replacing it if the slug exists
python -m app.cli export <deck> -o out.json
python -m app.cli decks [--json]          # list what is in the database
```

### API (manages your own decks)

```
POST /api/v1/decks/import        -> creates a deck of your own
GET  /api/v1/decks/{id}/export   -> the same JSON format the deck files use
```

An API import is deliberately **personal**: it is visible only to you and can never overwrite the
shared library. Publishing to the library is a CLI (i.e. operator) action.

### Deck format

```json
[
  {
    "kanji": "一",
    "kunyomi": "ひと・つ, ひと～",
    "onyomi": "イチ",
    "vocab": [
      { "tango": "一<いち>年<ねん>生<せい>", "imi": "student prvního ročníku, prvák" },
      { "tango": "＜一日＞＜ついたち＞", "imi": "prvního (v měsíci)" }
    ]
  }
]
```

`tango` carries furigana in two notations, both supported (and both half- and full-width brackets):
base characters followed by their reading, or an explicit kanji group followed by its reading.
`app/services/furigana.py` turns that into ruby segments.

---

## API

All endpoints live under `/api/v1`. Authentication is `Authorization: Bearer <JWT>`.

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/health` | | Health check, including the database |
| POST | `/auth/register` | | Create an account, returns a JWT |
| POST | `/auth/login` | | Sign in, returns a JWT |
| GET | `/auth/me` | ✔ | Current user |
| GET | `/decks` | opt. | Library decks, plus your own when signed in |
| GET | `/decks/{id}` | opt. | Full deck, parsed |
| GET | `/decks/{id}/export` | opt. | Deck as an importable JSON document |
| POST | `/decks/import` | ✔ | Import a JSON document as a deck of your own |
| POST | `/decks/custom` | ✔ | Build a deck from selected kanji / words |
| GET | `/decks/custom/{id}` | ✔ | The stored selections, for re-editing |
| PATCH | `/decks/custom/{id}` | ✔ | Rename or change the selection |
| DELETE | `/decks/{id}` | ✔ | Delete a deck you own |
| GET | `/quiz/modes` | | Exercise types and their answer format |
| POST | `/quiz/sessions` | opt. | Start a quiz (signed in ⇒ earns bamboo) |
| POST | `/quiz/sessions/{id}/answers` | | Submit one answer, get feedback + reward |
| GET | `/garden` | ✔ | Grid size, bamboo balance, planted tiles |
| GET | `/garden/shop` | ✔ | Plant catalogue |
| POST | `/garden/tiles` | ✔ | Plant (or replace) at `{x, y}` |
| DELETE | `/garden/tiles/{x}/{y}` | ✔ | Dig up, refunding half the price |
| POST | `/analyze` | | Furigana for arbitrary text |

The answer key never ships with a question: choice questions hide which option is right, and reading
questions send neither the reading nor the furigana. Both are revealed only in the response to an
answer submission, which also carries the character-by-character diff.

### Tokens

Access tokens are HS256 JWTs carrying `sub`, `iss`, `aud`, `iat`, `nbf`, `exp`, `jti` and a `typ`
claim that distinguishes access tokens from any other token type added later. Verification requires
issuer, audience and expiry, so a token minted for another service — or with `alg: none` — is
rejected. Everything token-shaped goes through `app/core/security.py`, so moving to RS256 with a key
pair means changing that one module.

---

## Project layout

```
kantanji/
├── data/                             # interchange JSON, seeds an empty database
│   ├── decks/Elementary_1-80.json
│   ├── plants.json
│   └── bamboo.png
├── backend/
│   ├── alembic/                      # migrations
│   ├── app/
│   │   ├── main.py                   # app factory, lifespan (connect + seed)
│   │   ├── cli.py                    # seed / import / export / decks
│   │   ├── core/                     # settings, password hashing, JWTs
│   │   ├── db/                       # engine, session, ORM models, seeding
│   │   ├── models/                   # domain models (no ORM above this line)
│   │   ├── schemas/                  # request/response DTOs
│   │   ├── repositories/             # all SQL lives here
│   │   ├── services/
│   │   │   ├── furigana.py           # parses the tango markup
│   │   │   ├── kana.py               # normalisation + the answer diff
│   │   │   ├── deck_io.py            # JSON import/export
│   │   │   ├── deck_catalog.py       # library / personal / custom decks
│   │   │   ├── quiz_service.py       # session lifecycle, scoring, rewards
│   │   │   ├── garden_service.py     # shop, grid and the bamboo wallet
│   │   │   ├── text_analyzer.py      # the reader's furigana engine
│   │   │   └── generators/           # pluggable exercise types
│   │   └── api/v1/                   # auth, decks, quiz, garden, analyze
│   ├── smoke_test.py                 # end-to-end against a real database
│   ├── live_check.py                 # end-to-end against a running deployment
│   └── Dockerfile
├── frontend/
│   ├── App.tsx
│   └── src/
│       ├── api/                      # fetch client + one module per resource
│       ├── components/               # Button, Ruby, KanaDiff, FuriganaToken, ...
│       ├── context/                  # AuthContext, GardenContext
│       ├── hooks/                    # useResponsive, useQuizSession, useDeckSelection
│       ├── lib/romaji.ts             # romaji → hiragana transliteration
│       ├── navigation/               # tiny dependency-free router
│       ├── screens/                  # Home, Login, Quiz, Reader, DeckBuilder, Garden
│       └── theme/                    # light + dark palettes
└── docker-compose.yml
```

Layering is strict: routes talk to services, services talk to repositories, and only repositories
touch SQLAlchemy. Nothing above the repositories sees an ORM object, which is also why no lazy load
can escape into a response.

---

## Configuration

Environment variables prefixed with `KANTANJI_`; see [backend/.env.example](backend/.env.example).

| Variable | Default | Meaning |
| -------- | ------- | ------- |
| `KANTANJI_DATABASE_URL` | `postgresql+asyncpg://kantanji:kantanji@localhost:5432/kantanji` | Must use the asyncpg driver |
| `KANTANJI_SECRET_KEY` | dev value | Signs the JWTs — **change before any non-local deployment** |
| `KANTANJI_ACCESS_TOKEN_TTL_SECONDS` | `604800` | Token lifetime |
| `KANTANJI_DATA_DIR` | `../data` | Seed JSON |
| `KANTANJI_SEED_ON_STARTUP` | `true` | Import `data/` when the app starts |
| `KANTANJI_BAMBOO_PER_POINT` | `10` | Reward rate |
| `KANTANJI_GARDEN_SIZE` | `8` | Grid is `size × size` |
| `KANTANJI_MAX_ANALYZE_LENGTH` | `5000` | Reader input limit |

---

## Extending the app

- **New deck** — drop a JSON file in `data/decks/` and restart, or `python -m app.cli import`.
- **New plant** — add an entry to `data/plants.json` and reseed.
- **New exercise type** — add a class in `backend/app/services/generators/` implementing the
  `QuestionGenerator` protocol (`answer_type` `"choice"` or `"text"`) and register it in
  `registry.py`. It appears in `/quiz/modes`, on the home page and in the reward flow automatically.
- **New screen** — add a component in `frontend/src/screens/` and one entry in
  `frontend/src/navigation/routes.ts`; a `title` puts it in the header menu and `requiresAuth: true`
  gates it behind sign-in.
- **Schema change** — edit `app/db/models.py`, run `alembic revision --autogenerate`, review the
  generated migration, then `alembic upgrade head`.

---

## Current limitations

Deliberate for this stage of the project:

- **The reader's dictionary is the app's own library.** With 80 kanji and 486 words loaded it
  annotates a lot of ordinary text, but it is not a morphological analyser: it cannot pick between
  on and kun readings for a character it only knows in isolation, and it offers every candidate
  instead. Dropping in MeCab/fugashi would only change `TextAnalyzer.analyze`.
- The reader rebuilds its dictionary per request. Fine at this size; worth a cache keyed on the
  deck table if the library grows by orders of magnitude.
- Quiz sessions are held in memory, so an in-progress test is lost when the backend restarts.
  Everything else — accounts, decks, gardens, bamboo — is in Postgres.
- There is no progress history yet, only the score of the round you are playing.
- Passwords use PBKDF2-HMAC-SHA256 at 200k rounds rather than argon2. It is isolated in
  `app/core/security.py` behind `hash_password`/`verify_password`.
- The deck builder loads a whole deck and renders every kanji as a plain list. Fine for 80; a
  `FlatList` would be wanted for several hundred.

---

## Tests

```bash
cd backend
pip install httpx                                   # only needed for smoke_test.py

# End to end against a real database (creates and deletes its own rows).
KANTANJI_DATABASE_URL=postgresql+asyncpg://kantanji:kantanji@localhost:5432/kantanji \
  python smoke_test.py

# End to end against a running deployment, through the nginx proxy.
python live_check.py http://localhost:3000
```

`smoke_test.py` covers the furigana parser, the ½-point grading rules, JWT signing and every way a
token can be rejected, deck import/export round-tripping, custom decks and their privacy, the
garden economy, and the reader. `live_check.py` re-checks the same flows over HTTP against the
deployed containers.
