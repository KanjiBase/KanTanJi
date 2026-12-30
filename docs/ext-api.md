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
`Retry-After`. Counted in the server process's memory (it runs as one process); addresses and tokens are counted
apart, so a flood of addresses cannot push a token's count out.

**Per address** (only `POST /connect`, which has no token yet): the address is the client's, not
the proxy's. `X-Forwarded-For` is believed only from a peer in `KANTANJI_TRUSTED_PROXIES`
(addresses, CIDR blocks or host names, comma-separated; default loopback only, `127.0.0.0/8,::1/128`;
a host name is looked up again every 30 s, and one that does not resolve trusts nobody), and then
the client is the rightmost entry that is not itself a trusted proxy (`app/core/client_address.py`).
An entry that is not an IP address counts as the peer itself, and `X-Real-IP` is not read. What a
client writes into the header itself counts for nothing. IPv6 clients are counted by their `/64`,
which one subscriber usually holds whole.

`docker-compose.yml` trusts the frontend's nginx by its service name (`127.0.0.1,::1,frontend`), so
no network or address has to be pinned; nginx sets `X-Forwarded-For` to `$remote_addr`,
replacing what the client sent. The backend's own port is published on `127.0.0.1:8000` only, so
from elsewhere every request goes through nginx on `:3000`. Behind another proxy, set
`KANTANJI_TRUSTED_PROXIES` to that proxy's address; never to a whole private range, or a client on
that range (Docker's gateway, the LAN) could pick a fresh address for every request.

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

`deck_ids`: 1–5 decks from `GET /decks` (`422` for an empty list or more than 5, `404` for one the
learner cannot use). **Omitted**, the server chooses, for a game that does not offer decks (Yashiro):
the decks of `GET /decks` the learner has answered anything in (practice, homework or a game),
the most recently answered first, then the others in the order `GET /decks` lists them, 5 at most
(`game_service.decks_to_deal`; equal times keep the listed order). The device does the same from what
it knows: a deck is as recent as the last review of any of its words.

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

## For games: traits, hints, connecting, the shop and saves

*Built for Yashiro (`games/yashiro/`). This section is the contract; the server and the game
are written against it. The server side is in place; traits and hints are on the device too
(`frontend/src/games/api/`).*

### Traits of a session item

Each item in `POST /sessions` also carries what a game may draw from it without learning its answer:

```json
{"item": "word:…", "standing": "faded",
 "traits": {"kind": "noun", "level": 3, "families": ["f3", "f9"]}}
```

- `kind`: `noun`, `verb`, `adjective` or `other` (`exercises/similarity.word_type`). Distractors
  already share the prompt's kind, so it gives nothing away. `word_type` falls back to `noun`, so
  `other` is not sent today; a game should still accept it.
- `level`: 1–5, from where the word stands in its course: `1 + place × 5 ÷ lessons` for the
  word's lesson (a course of two lessons gives 1 and 3); a word in no lesson goes by its place among
  the deck's words instead.
- `families`: opaque ids, one per kanji of the word, **random per session**: two items share an id
  when their words share that kanji. The kanji itself is not named. Drawn when the session starts
  and kept with it (`app/services/game_traits.py`).

### Hints

```json
POST /sessions/{id}/hints
{"item": "word:…"}
→ {"item": "word:…", "surface": "電車", "reading": "でんしゃ", "meaning": "vlak"}
```

Only for an item whose standing is `new` (otherwise `422`). After a hint, a right answer about that
item in this session counts at most half (`counts` ≤ 0.5): the player has just seen it. Asking
again returns the same hint. An item not in the session is `422` too. On the device the same rule
holds, and the answer is handed in with `"hinted": true`, so the sync counts it at most half as well.

### Connecting a game (device code)

An outside game never sees the password. It asks for a code, the learner approves it in KanTanJi,
and the game gets its own token:

```json
POST /connect                                     (no token; 10 a minute per address)
{"app": "yashiro", "name": "Yashiro on Pixel 7", "scopes": ["practice", "progress:read", "spend"]}
→ 201 {"device_code": "…", "user_code": "KQ7M-X4PD", "expires_in": 600, "interval": 5}

POST /connect/poll
{"device_code": "…"}
→ {"status": "pending"}
→ {"status": "approved", "token": "ktj_…", "app": "yashiro", "scopes": […]}   (only once)
```

`app` matches `^[a-z][a-z0-9-]{1,31}$`; `name` is 1–60 characters; `scopes` at least one (`422`
otherwise). The user code has 8 characters from an alphabet without look-alikes (no 0/O, 1/I/L),
shown `XXXX-XXXX` and accepted in either case, with or without the dash. Polling faster than
`interval` gives `429` (with `Retry-After`); an unknown code `404`. A code that has ended gives
`410` with why, `{"detail": "…", "reason": "expired" | "denied" | "collected"}`:

| `reason` | |
| --- | --- |
| `expired` | not approved and collected within `expires_in`; ask for a new code |
| `denied` | the learner denied it, or approved it and revoked the token before the game collected it |
| `collected` | the token was handed out already (to this game or to whoever holds the device code) |

`approved` carries the scopes granted, which may be fewer than asked for. Only a hash of the
device code is kept, and the token's key exists only in the reply that hands it out.

The learner approves in *Settings → Apps* (KanTanJi API, with their sign-in):

| | |
| --- | --- |
| `GET /api/v1/tokens/connect/{user_code}` | `{app, name, scopes, expires_at}` |
| `POST /api/v1/tokens/connect/{user_code}` | `{"password": "…", "scopes": [...]}` (may drop scopes, never add) → `204` |
| `DELETE /api/v1/tokens/connect/{user_code}` | deny → `204` |

**A link** may carry the code: `<server>/?connect=KQ7M-X4PD#/settings` (or
`#/settings?connect=…`) opens *Settings → Apps* with the code filled in, asking a signed-out
visitor to sign in first. It only fills the field: anyone can send such a link, so the learner
checks the code against the game's screen and presses *Continue* themselves (RFC 8628, 5.4). For a
request reached by a link, `spend` starts unticked; the learner ticks it if they want the game to
spend. Once the code is approved, denied or gone, it is taken out of the address and Settings no
longer asks to sign in for it.

Approving makes a personal token exactly as `POST /api/v1/tokens` does (password checked under the
account lock; a wrong one is `403`, more scopes than asked `422`); it shows up in the token list
and is revoked the same way. It lasts until revoked and is named after the game's `name`. One the
game has not collected when the code expires is deleted (its key was never shown to anyone): when
the game polls again, or when the next code is asked for. An
unknown code is `404`; one expired or already approved or denied, `410`. A personal token cannot
approve (these routes take the app's own sign-in only).

**On the web** a game served by KanTanJi itself (`/games/<app>/`, the same origin) uses the app's
sign-in instead, read from the page's storage (`localStorage["@kantanji/session"]`, `.token`), and
names its app in each request that needs one.

### Scope `spend`

| Scope | Allows |
| --- | --- |
| `spend` | buying from an app's shop, using its items |

### The shop

Each app that sells anything has a catalogue on the server (`data/game-catalogs/<app>.json`). An
app without one cannot spend. A personal token may use only its own app's shop (`403` otherwise);
the app's own sign-in may use any.

```json
GET /apps/{app}/shop?language=cs                    (practice)
→ {"items": [{"id": "tower.monk", "name": "Monk", "kind": "permanent", "price": 400,
              "requires": [], "max_stack": 1, "owned": 0}, …],
   "balances": [{"currency": "bamboo", "amount": 812}]}

POST /apps/{app}/shop/{item_id}                     (spend)
{"purchase_id": "<uuid from the game>"}
→ {"item": "tower.monk", "owned": 1, "spent": 400, "balances": [{"currency": "bamboo", "amount": 412}]}

POST /apps/{app}/items/{item_id}/use                (spend)
{"use_id": "<uuid from the game>"}
→ {"item": "charm.omamori.yakuyoke", "owned": 2}
```

- `kind`: `permanent` (owned once; buying it again returns `owned: 1, spent: 0`), `consumable`
  (a stack up to `max_stack`; buying past it is `409`) or `instant` (used up the moment it is
  bought, like a coin offering: `owned` stays 0).
- `requires`: item ids that must be owned first (`422` otherwise).
- Not enough bamboo: `409`, `"Not enough bamboo: this costs 400."`, which never names the balance.
  The price is the catalogue's; the game never sends one.
- Sending the same `purchase_id` or `use_id` again returns the first result and changes nothing
  (sent with another item: `409`). Only a purchase or use that went through is remembered, so one
  refused for want of bamboo can be sent again later; buying a permanent item already owned
  (`spent: 0`) changes nothing and is not remembered either. Using an item you have none of: `409`;
  using one that is not `consumable`: `422`.
- Bamboo is taken under the same garden lock as every other payment.
- `name` is in `language` (`en` when absent or not translated). The balance is `progress:read`'s
  to see, in every shop reply and refusal: `balances` is empty without it, as in a finished
  session's reply.
- No such app's shop, or no such item in it: `404`.

The server reads the catalogues when it starts and will not start with a broken one: ids unique,
`requires` naming items in the same catalogue that are `permanent`, no item requiring itself,
prices above zero, a name in `en`, `max_stack` 1 unless `consumable`.

Catalogue file:

```json
{"app": "yashiro", "items": [
  {"id": "tower.monk", "name": {"en": "Monk", "cs": "Mnich"}, "kind": "permanent", "price": 400,
   "requires": [], "max_stack": 1}
]}
```

### Saves

```json
GET /apps/{app}/save                                (practice)
→ {"version": 7, "data": {…}, "updated_at": "…"}      (version 0 and {} before the first save)

PUT /apps/{app}/save                                (practice)
{"version": 7, "data": {…}}
→ {"version": 8, "updated_at": "…"}
```

`data` is any JSON object up to 32 KB, counted as compact UTF-8 JSON (`413` past it). `version`
must be the one last read; else `409` with the stored save beside the reason,
`{"detail": "…", "version": 8, "data": {…}, "updated_at": "…"}`, so the game can merge. The server
reads nothing in a save: it is for what only the game cares about (stars, maps opened, settings).
What costs bamboo lives in the shop. A personal token reads and writes only its own app's save
(`403` otherwise). Only a known game has a save: one with a catalogue in `data/game-catalogs/`
(today `yashiro`); any other app is `404`, for the app's own sign-in too, so no name it sends makes a
row.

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
