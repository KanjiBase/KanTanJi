# External API (`/api/ext/v1`)

The API games and other outside apps use to practise with a learner's words and pay them bamboo.
Games inside KanTanJi use the same contract on the device itself (`frontend/src/games/api/`), with
no network and no token; outside games (Unity, a script, a web page) call the server.

The server takes no rule from the game. A game says what it wants to ask and what the player did;
the server builds the question, keeps the answer key, grades the answer, and decides what it counts
for and what it pays. There is no rule a game could set that makes cheating pay.

## Signing in

Every request sends `Authorization: Bearer <token>`, one of:

- a **personal token** (`ktj_…`), made by the learner in *Settings → Apps and tokens* (or
  `POST /api/v1/tokens` with their password). It opens this API only, never `/api/v1`. It is shown
  once, kept only as a hash, and can expire or be revoked; changing the password revokes them all.
- the app's own sign-in (a JWT from `/api/v1/auth/login`), which may do everything here.

| Scope | Allows |
| --- | --- |
| `practice` | `GET /decks`, game sessions (with how each item stands, which playing needs) |
| `progress:read` | `GET /wallet`, and the balance in a finished session's reply |

`GET /me` and `GET /currencies` need only a valid token. Any web page may call this API (CORS `*`,
no cookies); `/api/v1` keeps its own origin list.

**Rate limit:** `KANTANJI_EXT_REQUESTS_PER_MINUTE` (240) per token or account; past it, `429` with
`Retry-After`. Counted in the server process's memory (it runs as one process).

## Endpoints

| | |
| --- | --- |
| `GET /me` | `{display_name, scopes, app}` (`app`: what the token was made for) |
| `GET /currencies` | `[{id: "bamboo", name, daily_limit, sellable: false}]` |
| `GET /wallet` | `{balances: [{currency, amount}]}` |
| `GET /decks` | `[{id, title}]`: the decks a session can be dealt from |
| `POST /sessions` | start a session, get its items |
| `POST /sessions/{id}/questions` | a question about one item |
| `POST /sessions/{id}/answers` | answer it, get the grade and the solution |
| `POST /sessions/{id}/finish` | pay and record, once |

### Starting a session

```json
POST /sessions
{"deck_ids": ["genki-1"], "lesson_keys": ["L3"], "size": 10,
 "skills": ["meaning", "reading"], "forms": ["choice"], "mix": "mixed",
 "language": "cs", "app": "yashiro"}
```

`app` is used only with the app's own sign-in; a personal token names its own. `mix`: `mixed`
(about 60 % fading, 30 % known, 10 % new), `review` (nothing new) or `new` (new first). The deal is
`backend/app/services/practice_queue.py`, the same rule the device uses.

```json
{"session_id": "…", "expires_at": "…",
 "items": [{"item": "word:…", "standing": "faded"}, {"item": "word:…", "standing": "new"}]}
```

Items carry no word, reading or meaning: any of them is the answer to some question. `standing` is
`new`, `learning`, `known`, `faded` or `often_missed`. There is never a count of what is waiting
(PRINCIPLES.md, 9). A session lasts `KANTANJI_GAME_SESSION_MINUTES` (120); an account has at most
10 open and may start 200 a day.

### Questions

```json
POST /sessions/{id}/questions
{"item": "word:…", "skill": "meaning", "form": "choice", "options": 4}
```

| skill \ form | `choice` | `typed` |
| --- | --- | --- |
| `meaning` | word → meaning | — |
| `reading` | word → reading | word → reading, typed in kana |
| `recall` | meaning → word | meaning → reading, typed |

Ask about any item of the session as often as the game likes (up to 6 questions per item), so a
missed word can come back. The reply has the prompt and the options, never which is right:

```json
{"question_id": "…", "item": "word:…", "skill": "meaning", "form": "choice",
 "prompt": {"surface": "山", "reading": "やま", "segments": […], "meaning": null, …},
 "options": [{"id": "…", "text": "hora"}, …], "typed_input": "kana"}
```

A reading question shows the word without its reading; a recall question shows only the meaning.
A choice may get fewer options than asked when the deck is small.

### Answers

```json
POST /sessions/{id}/answers
{"question_id": "…", "option_id": "…"}          // or "text": "やま" for typed
```

```json
{"question_id": "…", "credit": 1, "counts": 1, "moves_schedule": true,
 "solution": {"surface": "山", "reading": "やま", "meaning": "hora", "correct_option_id": "…"}}
```

One answer per question: sending it again, whatever it says, returns the first result.

**What an answer counts for** depends on the form of the question, as the server issued it
(`app/exercises/evidence.py`, `data/evidence-fixtures.json`):

| Question | A right answer counts |
| --- | --- |
| typed, or a choice of 4 or more | fully |
| a choice of 3 | half (`counts` 0.5) |
| a choice of 2 | in the statistics only: the schedule does not move, paid flat |

A wrong answer always counts.

### Finishing

```json
POST /sessions/{id}/finish
{"rewards": [{"currency": "bamboo", "amount": 35}], "balances": [{"currency": "bamboo", "amount": 812}],
 "capped": false, "progress": [{"item": "word:…", "skill": "meaning", "standing": "learning"}]}
```

Pays the answers as practice does (combo and mistakes, `practice_payout.py`), choices of two flat
(`KANTANJI_CARD_BAMBOO` each). All games together, here and on the device, pay at most
`KANTANJI_GAME_BAMBOO_PER_DAY` (150) a UTC day (not the player's: an offset the caller picks
could spread one day over two); past it `capped` is true and playing still teaches. Every answer is recorded
(`answer_events.source = "game"`, `app`) and moves the schedule. Finishing again returns the same
result; an expired session cannot be finished and pays nothing.

### Errors

`401` no or bad token · `403` missing scope · `404` no such session, deck or question ·
`409` finished session, or its deck changed · `410` expired · `422` not allowed (item not in the
session, skill not started, form not available) · `429` too many requests, questions or sessions.
Each has `{"detail": "<a sentence>"}`.

## Walkthrough

```bash
API=http://localhost:8000/api/ext/v1
TOKEN=ktj_…                                  # Settings → Apps and tokens
H="Authorization: Bearer $TOKEN"

curl -s -H "$H" $API/decks
S=$(curl -s -H "$H" -H 'Content-Type: application/json' \
  -d '{"deck_ids":["<deck id>"],"size":5,"skills":["meaning"],"forms":["choice"]}' $API/sessions)
SID=$(echo "$S" | jq -r .session_id); ITEM=$(echo "$S" | jq -r '.items[0].item')
Q=$(curl -s -H "$H" -H 'Content-Type: application/json' \
  -d "{\"item\":\"$ITEM\",\"skill\":\"meaning\",\"form\":\"choice\"}" $API/sessions/$SID/questions)
echo "$Q" | jq '.prompt.surface, [.options[].text]'
OPT=$(echo "$Q" | jq -r '.options[0].id'); QID=$(echo "$Q" | jq -r .question_id)
curl -s -H "$H" -H 'Content-Type: application/json' \
  -d "{\"question_id\":\"$QID\",\"option_id\":\"$OPT\"}" $API/sessions/$SID/answers | jq
curl -s -H "$H" -X POST $API/sessions/$SID/finish | jq
```

The schema is in the server's OpenAPI page (`/docs`), under *external*.
