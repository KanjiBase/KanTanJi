# Kantanji

A Japanese vocabulary trainer. The app shows a word (**tango**) from a kanji deck and asks you to
pick its meaning (**imi**) out of four options.

- **Backend** — Python + FastAPI, JSON files as a mock database
- **Frontend** — React Native (Expo SDK 57) running as a web app *and* on iOS/Android from the same
  source
- **Deployment** — Docker Compose, ready for localhost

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

Stop with `Ctrl+C`, or `docker compose down`. Registered users survive restarts in the
`kantanji-data` volume; use `docker compose down -v` to wipe them.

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
├── data/
│   └── decks/
│       └── Elementary_1-80.json      # the mock database: drop more decks here
├── backend/
│   ├── app/
│   │   ├── main.py                   # app factory, CORS, router mounting
│   │   ├── core/                     # settings + password hashing / tokens
│   │   ├── models/                   # domain models (Deck, VocabItem, User)
│   │   ├── schemas/                  # request/response DTOs
│   │   ├── repositories/             # storage protocols + JSON implementations
│   │   ├── services/
│   │   │   ├── furigana.py           # parses the tango markup
│   │   │   ├── auth_service.py
│   │   │   ├── quiz_service.py       # session lifecycle
│   │   │   └── generators/           # pluggable exercise types
│   │   └── api/v1/                   # auth.py, decks.py, quiz.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── App.tsx                       # providers + app shell
│   └── src/
│       ├── api/                      # fetch client + one module per resource
│       ├── components/               # Button, Card, Ruby, AnswerOption, ...
│       ├── config/env.ts             # API base URL resolution
│       ├── context/AuthContext.tsx   # session state, persisted with AsyncStorage
│       ├── hooks/                    # useResponsive, useQuizSession
│       ├── navigation/               # tiny dependency-free router
│       ├── screens/                  # HomeScreen, LoginScreen, QuizScreen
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

## API

All endpoints live under `/api/v1`.

| Method | Path                                | Purpose                                   |
| ------ | ----------------------------------- | ----------------------------------------- |
| GET    | `/health`                           | Health check                              |
| POST   | `/auth/register`                    | Create an account, returns a bearer token |
| POST   | `/auth/login`                       | Sign in, returns a bearer token           |
| GET    | `/auth/me`                          | Current user (requires the token)         |
| GET    | `/decks`                            | Deck list with counts                     |
| GET    | `/decks/{deck_id}`                  | Full deck, parsed                         |
| GET    | `/quiz/modes`                       | Available exercise types                  |
| POST   | `/quiz/sessions`                    | Start a quiz                              |
| GET    | `/quiz/sessions/{id}`               | Current state of a quiz                   |
| POST   | `/quiz/sessions/{id}/answers`       | Submit one answer, get immediate feedback |

The correct answer is never sent with a question — it is only revealed in the response to an
answer submission, so the client cannot cheat.

## Configuration

Backend settings are environment variables prefixed with `KANTANJI_`; see
[backend/.env.example](backend/.env.example). The one that matters before any non-local deployment
is `KANTANJI_SECRET_KEY`.

## Extending the app

- **New deck** — drop a JSON file in `data/decks/` and restart the backend.
- **New exercise type** (imi → tango, kanji → reading, …) — add a class in
  `backend/app/services/generators/` implementing the `QuestionGenerator` protocol and register it
  in `registry.py`. It shows up in `/quiz/modes` automatically.
- **New screen** — add a component in `frontend/src/screens/` and one entry in
  `frontend/src/navigation/routes.ts`; give it a `title` to put it in the header menu, or
  `requiresAuth: true` to gate it behind sign-in.
- **Real database** — implement `DeckRepository` / `UserRepository` from
  `backend/app/repositories/base.py` and swap the instances in `backend/app/api/deps.py`. No
  service or route changes needed.

## Current limitations

These are deliberate for this stage of the project:

- Quiz sessions are kept in memory, so they are lost when the backend restarts.
- Results are not stored — there is no progress history yet.
- Tokens are HMAC-signed with a stdlib implementation rather than a JWT library, and passwords use
  PBKDF2 rather than argon2/bcrypt. Both are isolated in `backend/app/core/security.py`.

## Smoke test

`backend/smoke_test.py` exercises the furigana parser and walks the whole API (login → create
session → answer every question):

```bash
cd backend
pip install httpx
python smoke_test.py
```
