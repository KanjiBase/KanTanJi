# Kantanji

A Japanese vocabulary trainer with a garden to grow while you study.

- **Backend** — Python + FastAPI, JSON files as a mock database
- **Frontend** — React Native (Expo SDK 57) running as a web app *and* on iOS/Android from the same
  source
- **Deployment** — Docker Compose, ready for localhost

### Practice modes

| Mode | You see | You answer | Scoring |
| ---- | ------- | ---------- | ------- |
| **Word → meaning** | 一年生 (with furigana) | pick 1 of 4 meanings | 1 point |
| **Word → reading** | 一年生 (no furigana) | type いちねんせい | 1 point, or **½ point if you are one character off** |

Typed answers are aligned against the correct reading, so the exact characters you got wrong are
highlighted — and so are the ones you left out. You can type romaji (`ichinensei`) and it is
transliterated to kana as you go, so no Japanese IME is needed.

### Custom decks

Practising all 486 words is rarely what you want. The deck builder lets you assemble a deck out of
an existing one by picking **whole kanji** (everything they teach), **individual words**, or any mix
of the two — then practise only that. Saved decks appear next to the built-in ones everywhere, and
can be renamed, re-edited or deleted.

Selections are stored as references, not copies, so a deck stays a few kilobytes no matter how much
it contains. Decks belong to the account that made them.

### The garden

Every point pays **10 bamboo** (so a half point pays 5). Spend it in the plant shop on an 8×8
garden: plants, water features and decorations. Digging something up refunds half its price.
The garden belongs to an account — guests can practise, but earn nothing.

---

## Quick start (Docker — recommended)

```bash
docker compose up --build
```

Then open **http://localhost:3000**.

| Service  | URL                            | Notes                                   |
| -------- | ------------------------------ | --------------------------------------- |
| Web app  | http://localhost:3000          | nginx serving the static Expo web build |
| API      | http://localhost:8000          | FastAPI                                 |
| API docs | http://localhost:8000/docs     | Swagger UI                              |

nginx proxies `/api/` to the backend container, so the browser talks to a single origin and no CORS
configuration is needed.

Sign in with the seeded demo account — **`demo` / `demo1234`** — or use *Continue as guest*.

Stop with `Ctrl+C`, or `docker compose down`. Users and gardens survive restarts in the
`kantanji-state` volume; use `docker compose down -v` to wipe them.

---

## Running without Docker (development)

Two terminals. Requires **Python 3.11+** and **Node 22.13+**.

### 1. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows PowerShell:  .\.venv\Scripts\Activate.ps1
                                # macOS/Linux:         source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Check it: http://localhost:8000/docs

### 2. Frontend

```bash
cd frontend
npm install
npm run web        # browser at http://localhost:8081
```

The frontend figures out where the API lives on its own:

| Where it runs                        | API base URL it uses                    |
| ------------------------------------ | --------------------------------------- |
| `npm run web` (port 8081)            | `http://localhost:8000`                 |
| Served by nginx (Docker)             | same origin, proxied to the backend     |
| Expo Go on a phone                   | `http://<your-dev-machine-LAN-IP>:8000` |

Override it any time with `EXPO_PUBLIC_API_URL=http://host:8000 npm run web`.

### Running on a phone

```bash
cd frontend
npm start          # scan the QR code with Expo Go
```

The LAN IP is taken from the Metro bundler URL, so no hard-coded address is needed — just make sure
the backend listens on all interfaces (`uvicorn app.main:app --host 0.0.0.0 --port 8000`) and that
your firewall allows port 8000.

---

## Project layout

```
kantanji/
├── data/                             # read-only content that ships with the app
│   ├── decks/
│   │   └── Elementary_1-80.json      # drop more decks here
│   ├── plants.json                   # the shop catalogue
│   └── bamboo.png
├── state/                            # written at runtime, gitignored
│                                     # users.json, gardens.json, custom_decks.json
├── backend/
│   ├── app/
│   │   ├── main.py                   # app factory, CORS, router mounting
│   │   ├── core/                     # settings + password hashing / tokens
│   │   ├── models/                   # Deck, VocabItem, User, Garden, Plant
│   │   ├── schemas/                  # request/response DTOs
│   │   ├── repositories/             # storage protocols + JSON implementations
│   │   ├── services/
│   │   │   ├── furigana.py           # parses the tango markup
│   │   │   ├── kana.py               # normalisation + the answer diff
│   │   │   ├── auth_service.py
│   │   │   ├── deck_catalog.py       # built-in + user-built decks
│   │   │   ├── quiz_service.py       # session lifecycle, scoring, rewards
│   │   │   ├── garden_service.py     # shop, grid and the bamboo wallet
│   │   │   └── generators/           # pluggable exercise types
│   │   └── api/v1/                   # auth.py, decks.py, quiz.py, garden.py
│   ├── smoke_test.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── App.tsx                       # providers + app shell
│   └── src/
│       ├── api/                      # fetch client + one module per resource
│       ├── components/               # Button, Ruby, AnswerOption, KanaDiff, GardenGrid, ...
│       ├── config/env.ts             # API base URL resolution
│       ├── context/                  # AuthContext, GardenContext
│       ├── hooks/                    # useResponsive, useQuizSession
│       ├── lib/romaji.ts             # romaji → hiragana transliteration
│       ├── navigation/               # tiny dependency-free router
│       ├── screens/                  # Home, Login, Quiz, DeckBuilder, Garden
│       ├── theme/                    # light + dark palettes, spacing, radii
│       └── types/                    # mirrors the backend schemas
└── docker-compose.yml
```

## Deck data format

Each file in `data/decks/` is one deck; the file name becomes the deck id.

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
`app/services/furigana.py` turns that into ruby segments, which the frontend renders as furigana
above the kanji.

The reading exercise only draws on words that contain kanji *and* whose reading is pure kana —
entries like `チェコ人` or `日本、日本` would be unfair to type.

## Plant catalogue

`data/plants.json` is the shop. Add an entry and it appears in the app after a restart:

```json
{
  "id": "sakura",
  "name": "Cherry tree",
  "name_ja": "桜",
  "emoji": "🌸",
  "cost": 80,
  "category": "plants",
  "description": "Blossoms worth a hanami party."
}
```

`category` groups items in the shop (`plants`, `water`, `decor`).

## API

All endpoints live under `/api/v1`.

| Method | Path                            | Auth | Purpose                                   |
| ------ | ------------------------------- | ---- | ----------------------------------------- |
| GET    | `/health`                       |      | Health check                              |
| POST   | `/auth/register`                |      | Create an account, returns a bearer token |
| POST   | `/auth/login`                   |      | Sign in, returns a bearer token           |
| GET    | `/auth/me`                      | ✔    | Current user                              |
| GET    | `/decks`                        | opt. | Built-in decks, plus your own when signed in |
| GET    | `/decks/{deck_id}`              | opt. | Full deck, parsed                         |
| POST   | `/decks/custom`                 | ✔    | Build a deck from selected kanji / words  |
| GET    | `/decks/custom/{deck_id}`       | ✔    | The stored selections, for re-editing     |
| PATCH  | `/decks/custom/{deck_id}`       | ✔    | Rename or change the selection            |
| DELETE | `/decks/custom/{deck_id}`       | ✔    | Delete a deck                             |
| GET    | `/quiz/modes`                   |      | Exercise types and their answer format    |
| POST   | `/quiz/sessions`                | opt. | Start a quiz (signed in ⇒ earns bamboo)   |
| GET    | `/quiz/sessions/{id}`           |      | Current state of a quiz                   |
| POST   | `/quiz/sessions/{id}/answers`   |      | Submit one answer, get feedback + reward  |
| GET    | `/garden`                       | ✔    | Grid size, bamboo balance, planted tiles  |
| GET    | `/garden/shop`                  | ✔    | Plant catalogue                           |
| POST   | `/garden/tiles`                 | ✔    | Plant (or replace) at `{x, y}`            |
| DELETE | `/garden/tiles/{x}/{y}`         | ✔    | Dig up, refunding half the price          |

The answer key never ships with a question: choice questions hide which option is right, and
reading questions send neither the reading nor the furigana. Both are revealed only in the response
to an answer submission, which also carries the character-by-character diff.

## Configuration

Backend settings are environment variables prefixed with `KANTANJI_`; see
[backend/.env.example](backend/.env.example). Notable ones:

| Variable | Default | Meaning |
| -------- | ------- | ------- |
| `KANTANJI_SECRET_KEY` | dev value | Signs bearer tokens — **change before any non-local deployment** |
| `KANTANJI_DATA_DIR` | `../data` | Read-only decks and plant catalogue |
| `KANTANJI_STATE_DIR` | `../state` | Where users and gardens are written |
| `KANTANJI_BAMBOO_PER_POINT` | `10` | Reward rate |
| `KANTANJI_GARDEN_SIZE` | `8` | Grid is `size × size` |
| `KANTANJI_GARDEN_STARTING_BAMBOO` | `60` | What a new account begins with |
| `KANTANJI_GARDEN_REFUND_RATIO` | `0.5` | Fraction returned when digging up |

## Extending the app

- **New deck** — drop a JSON file in `data/decks/` and restart the backend.
- **New plant** — add an entry to `data/plants.json`.
- **New exercise type** — add a class in `backend/app/services/generators/` implementing the
  `QuestionGenerator` protocol (pick `answer_type` `"choice"` or `"text"`) and register it in
  `registry.py`. It shows up in `/quiz/modes`, on the home page and in the reward flow automatically.
- **New screen** — add a component in `frontend/src/screens/` and one entry in
  `frontend/src/navigation/routes.ts`; give it a `title` to put it in the header menu, or
  `requiresAuth: true` to gate it behind sign-in (that is how `garden` works).
- **Real database** — implement the protocols in `backend/app/repositories/base.py` and swap the
  instances in `backend/app/api/deps.py`. No service or route changes needed.

## Current limitations

These are deliberate for this stage of the project:

- Quiz sessions are kept in memory, so an in-progress test is lost when the backend restarts.
  Bamboo and gardens *are* persisted.
- There is no progress history — only the score of the round you are playing.
- Tokens are HMAC-signed with a stdlib implementation rather than a JWT library, and passwords use
  PBKDF2 rather than argon2/bcrypt. Both are isolated in `backend/app/core/security.py`.

## Checks

`backend/smoke_test.py` runs in-process against the app: the furigana parser, the kana comparison
rules, the ½-point grading, and a pass over every endpoint.

```bash
cd backend
pip install httpx
python smoke_test.py
```

`backend/live_check.py` hits a *running* deployment through the nginx proxy — useful after
`docker compose up` to confirm the whole chain works. It needs no dependencies beyond the standard
library.

```bash
python backend/live_check.py                       # defaults to http://localhost:3000
python backend/live_check.py http://localhost:8000 # or straight at the API
```
