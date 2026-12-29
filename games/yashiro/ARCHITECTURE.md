# Yashiro — architecture

How the game is put together, so several people (or agents) can build parts of it at once. What
the game *is* lives in [DESIGN.md](DESIGN.md); the server contract in
[docs/ext-api.md](../../docs/ext-api.md). Change this file first when an interface changes.

Godot **4.8** (`.godot-version`), GDScript with static types everywhere (`var x: int`,
`func f() -> void`), the Compatibility renderer (web and older phones). Logical screen 1920×1080,
landscape, stretched (`canvas_items`, `expand`).

## Layout and owners

| Folder | What | Depends on |
| --- | --- | --- |
| `sim/` | The rules of a battle: pure `RefCounted` classes, no nodes, no I/O, no randomness except a seeded `RandomNumberGenerator`. Deterministic: the same inputs give the same events. | `content/` data only |
| `game/` | Glue that is not drawing: `content.gd` (autoload `Content`, loads `content/*.json`), `tasks.gd` (which question an action asks), `loadout.gd` (what the shop and save add to a run). | `sim/`, `api/` |
| `api/` | Talking to KanTanJi: autoloads `Api`, `Connect`, `Session`, `Shop`, `SaveGame`. | — |
| `input/` | `romaji.gd`: romaji → kana, a port of `frontend/src/lib/romaji.ts`, checked against `data/romaji-fixtures.json`. | — |
| `assets/` | Art, sound, fonts, shaders; `assets.gd` (autoload `Assets`) resolves ids to resources through `assets/manifest.json`. `CREDITS.md` lists every file's source and licence. | — |
| `scenes/` | Everything drawn: title, connect, map select, battle, shrine, results. Reads `sim/` state, turns `sim` events into effects, sends player actions as commands. | all of the above |
| `tests/` | GUT tests, mirroring the folders (`tests/sim/test_*.gd`, …). Run headless. | |

Nothing in `sim/`, `game/tasks.gd` or `input/` may touch the scene tree, the network or files.
That is what makes them testable headless and cheap to balance.

## Running

```bash
godot --headless --path games/yashiro --import                       # once, after new assets
godot --headless --path games/yashiro -s addons/gut/gut_cmdln.gd      # all tests
godot --path games/yashiro --write-movie shots/f.png --fixed-fps 30 --quit-after 300 \
      res://scenes/dev/<scene>.tscn                                   # frames to look at
```

`godot` is `$GODOT_PATH` (set by the installer on this machine). Dev scenes that drive themselves
with a bot live in `scenes/dev/`, for Movie Maker screenshots and for watching the balance.

## The battle simulation (`sim/`)

Fixed step: `Run.STEP = 1.0 / 30.0`. The battle scene accumulates frame time (scaled by the time
scale, 0.4 while a question is open) and calls `run.step()` once per step.

```gdscript
class_name Run extends RefCounted
static func create(map: Dictionary, items: Array[ItemInfo], loadout: Loadout, rng_seed: int) -> Run
func step() -> Array[Dictionary]          # advance STEP seconds, return the events of that step

# Commands. Each returns "" on success or a reason key ("no_spirit", "cooldown", "not_owned", …).
# The scene calls them only after the matching question was answered right (see game/tasks.gd).
func build(pad_id: String, tower_id: String) -> String
func upgrade(tower_uid: int, branch: String = "") -> String   # branch "a"/"b" for tier 3
func break_shield(yokai_uid: int) -> String                    # one layer; also cracks families
func cast(tower_uid: int) -> String                            # needs a full charge
func charge(tower_id: String, amount: float) -> void           # a right answer of that tower's task
func answered(right: bool) -> void                             # feeds the focus combo
func mark_missed(item: String) -> void                         # the word returns next wave, +1 layer
func place_charm(charm_id: String, target: String) -> String   # pad/tower uid/path segment
func cooldown(action: String, key: String, seconds: float) -> void

# Read-only state for drawing (no setters from outside):
var phase: StringName            # &"prepare", &"wave", &"won", &"lost"
var wave: int                    # 1-based; 0 before the first
var lives: int
var spirit: int
var combo: float                 # 1.0, 1.5, 2.0, 3.0
var yokai: Array[Yokai]          # alive and on the board
var towers: Array[Tower]
func path_position(distance: float, path_index: int) -> Vector2   # logical pixels
func can(action: String, key: String) -> String                   # "" if allowed now
```

`Yokai`: `uid, item, kind (StringName: kappa/tengu/kitsune/hitodama/nopperabo/oni/kamaitachi/tsuchigumo),
path_index, distance, hp, max_hp, shield_layers, cracked (0..1), statuses (Dictionary name → seconds), gold (faded)`.
`Tower`: `uid, tower_id, pad_id, tier (1..3), branch ("", "a", "b"), hp, max_hp, charge (0..1), charms`.
`ItemInfo`: `item, standing, kind, level, families: PackedStringArray` (straight from the session's
items, see ext-api.md "Traits").

**Events** are dictionaries with a `type` and fields, emitted in order:
`wave_prepare {wave, seconds, preview: [{uid?, kind, item}]}`, `wave_start {wave}`,
`spawn {uid}`, `shot {tower_uid, target_uid, projectile}`, `hit {uid, damage, shielded}`,
`shield_broken {uid, layers_left}`, `cracked {uid, by_uid, family}`, `killed {uid, spirit}`,
`leaked {uid, lives_left}`, `tower_hit {tower_uid, damage, by_uid}`, `tower_destroyed {tower_uid, saved_by}`,
`ability {tower_uid, ability}`, `combo {value}`, `spirit {value, delta}`, `won {stars}`, `lost {}`.
The scene draws from events plus state; it never changes state itself.

**Which yokai a word becomes** (`sim/spawner.gd`, from DESIGN.md "Yokai"): `kind` → kappa (noun),
tengu (verb), kitsune (adjective), other → kappa; standing `known` → hitodama swarm,
`new` → nopperabō, `faded` → `gold = true`, `often_missed` → oni (and waves 4 and 8 promote the
weakest word to oni). Missed words lead the next wave with +1 layer. Level sets health.

## Content (`content/`, owned by the sim)

Balance lives in JSON, read by `Content`. Units: logical pixels, seconds, spirit.

- `towers.json`: `{"archer": {"cost": 60, "hp": 100, "task": {"skill": "reading", "form": "choice"},
  "tiers": [{"damage": 8, "rate": 1.6, "range": 260, "upgrade_cost": 0}, {…}, {…}],
  "branches": {"a": {"id": "tametomo", …stats}, "b": {"id": "hamaya", …}},
  "ability": {"id": "kaburaya", "charge_per_answer": 0.34, …}, "shop_item": null}, …}`.
  `shop_item` names the catalogue id that unlocks it (`"tower.monk"`), or null if free.
- `yokai.json`: per kind: `hp_per_level, speed, shield_layers, area_resist, traits{…}`.
- `charms.json`: per charm id (matching the catalogue): where it goes and its effect numbers.
- `maps/<id>.json`: `{"id": "bamboo_grove", "paths": [[[x, y], …]], "pads": [{"id": "p1", "x": …, "y": …}],
  "shrine": [x, y], "waves": 8, "night": false, "unlock_after": null}`.
- `waves.json`: per wave number: how many words, which modifiers, boss or not.

The shop catalogue (prices, what exists) is **not** here: it is the server's
`data/game-catalogs/yashiro.json`, fetched with `GET /apps/yashiro/shop`. Content refers to its ids.

## Which question an action asks (`game/tasks.gd`)

```gdscript
class_name Tasks extends RefCounted
# → {"skill": "meaning", "form": "choice", "item": "word:…"} or {} when no word fits.
static func for_action(action: StringName, run: Run, context: Dictionary, asked: Dictionary) -> Dictionary
```

Actions: `&"break"` (context `{yokai_uid}`), `&"build"` (`{pad_id, tower_id}`), `&"upgrade"`
(`{tower_uid}`; tier 2 → reading choice, tier 3 → reading typed), `&"cast"` (`{tower_uid}`, the
tower's `task`), `&"boss"` (stage 1 reading choice, stage 2 meaning choice). The table is
DESIGN.md "Actions and their tasks". Words for build/upgrade come from the next wave first, then
the weakest standing; `asked` counts questions per item so none passes the server's 6.

## Talking to KanTanJi (`api/`)

All calls are `await`ed and return a `Dictionary`; failures return `{"error": status, "detail": "…"}`
and never throw. Nothing else in the game builds URLs.

What `Api` hands back:

- A 2xx JSON object as it is; a 2xx JSON **array** wrapped as `{"items": [...]}` (a `Dictionary`
  is always returned); an empty 2xx as `{}`.
- Anything else as `{"error": status, "detail": "…"}`, plus `"body"` (the server's JSON object, e.g.
  a 409 save conflict or a 410's `reason`) and `"retry_after"` (seconds) on 429.
- No reply: `error` is `ApiTransport.NETWORK_ERROR` (0). `"sent": false` is added when the request
  surely never left the device (no server chosen, `HTTPRequest.request()` failed); without it the
  server may have acted on the request.
- `unauthorized` is emitted on a 401 to a request that carried the token.
- The details the client writes itself are translated (`tr()`, keys `CLIENT_*` in
  `i18n/client.csv`, columns `keys,en,cs`, registered next to `i18n/strings.csv`); a server's
  `detail` is passed through as it came.

```gdscript
# Api (api.gd)
var base_url: String                         # web: the page's origin; phone: chosen at connect
var token: String                            # personal token, or the app's sign-in on the web
signal unauthorized
func request(method: int, path: String, body: Variant = null) -> Dictionary   # path under /api/ext/v1
func request_at(server: String, method: int, path: String, body: Variant = null) -> Dictionary  # no token
static func normalize_base_url(value: String) -> String

# Connect (connect.gd) — the device-code flow, token kept in user://auth.cfg
signal connected
func is_connected_to_server() -> bool
func instructions() -> String                  # "Open KanTanJi Settings → Apps and tokens …", translated
func start(server: String, device_name: String) -> Dictionary   # {user_code, expires_in} | error | {status: "cancelled"}
func poll_until_done() -> Dictionary           # {status: "approved"|"expired"|"denied"|"cancelled"} | error
func cancel() -> void                          # stop waiting for the code
func from_web_page() -> bool       # on the web: use the KanTanJi sign-in from localStorage if present
func sign_out() -> void

# Session (session.gd) — one per run
var last_error: Dictionary                     # why the last start() returned no items; {} otherwise
func start(size: int = 30, deck_ids: PackedStringArray = []) -> Array[ItemInfo]
func ask(item: String, skill: String, form: String) -> Dictionary     # the question (no key)
func prefetch(item: String, skill: String, form: String) -> void      # ask ahead; ask() returns it at once
func questions_left(item: String) -> int
func answer(question_id: String, option_id: String = "", text: String = "") -> Dictionary
func hint(item: String) -> Dictionary
func finish() -> Dictionary                                           # rewards, capped, balances

# Shop (shop.gd)
func catalogue(refresh: bool = false) -> Dictionary   # items with owned, balances; cached
func buy(item_id: String) -> Dictionary             # makes its own purchase_id
func use(item_id: String) -> Dictionary             # makes its own use_id
func owns(item_id: String) -> int

# SaveGame (save_game.gd) — local copy in user://save.json, synced with the server
var data: Dictionary
var dirty: bool                                     # local changes the server has not taken yet
var last_error: Dictionary                          # the last failed sync; {} after one that worked
func load_save() -> void
func store() -> void                                # PUT; on 409 merges (max stars, union of maps) and retries once
func record_stars(map_id: String, stars: int) -> void   # these three write user://save.json at once
func open_map(map_id: String) -> void
func set_setting(key: String, value: Variant) -> void
```

The game's app id is `yashiro`. Session start asks for skills `["meaning", "reading", "recall"]`,
forms `["choice", "typed"]`, mix `mixed`, and sends **no** `deck_ids`: the server then deals from
the learner's own decks. `deck_ids` is there for a later deck picker; an empty list is not sent.

**Server address.** Typed without a scheme, `normalize_base_url` picks plain `http` only when the
host (everything before the first `:` or `/`) is exactly `localhost`, `127.0.0.1` or in
`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`; everything else gets `https`
(`localhost.example.com` too). A typed scheme is kept.

**Connecting.** `start()` asks the new server for a code through `request_at` (no token) and leaves
`Api.base_url`, `Api.token` and `user://auth.cfg` alone; they switch to the new server only when the
code is approved. So a code that expires, is denied or is `cancel()`led loses nothing, and there is
nothing to restore. Every `start()`, `cancel()`, `sign_out()` and `poll_until_done()` bumps a
generation; a poll loop or `start()` that finds it changed after a sleep or a request returns
`{"status": "cancelled"}` without another request and without touching the newer code. A 410 from the
poll carries `{"reason": "expired"|"denied"|"collected"}`: `denied` ends as `"denied"`, the rest as
`"expired"`. No reply keeps polling until the code would expire; 429 slows down by 5 s.

**Questions per item.** `Session` counts a question before sending it (so prefetches side by side
cannot pass the server's 6) and gives the count back only when nothing was issued: a 429, or
`"sent": false`. No reply after sending keeps the count, since the server may have issued it.

**Shop ids.** The `purchase_id` / `use_id` of a buy or use waiting for a definite reply is kept in
`user://shop_pending.json`, written before the request goes out and cleared on a 2xx or 4xx. No
reply or a 5xx keeps it, so the retry, even after a restart, is the same purchase.

**The save.** `user://save.json` is `{version, dirty, owner, data}`. Only `data` goes to the server:

| `data` key | |
| --- | --- |
| `stars` | `{map_id: 0..3}`, the best result per map; a merge keeps the higher |
| `opened` | `[map_id, …]`, maps the player may enter; a merge keeps the union, sorted |
| `settings` | `{…}`, e.g. `calm`, `volume`; a merge keeps the side with the newer `settings_at` |
| `settings_at` | unix seconds of the last settings change |
| anything else | a merge keeps this device's value, and the other side's keys it lacks |

`owner` is `sha256(base_url + "\n" + display_name)`, the server and the account (`GET /me`) the save
belongs to. Before the first sync for a token `SaveGame` asks `/me`: a local save of another owner is
dropped for the server's (never merged into it; unsynced changes in it are lost), one with no owner
(made before any connection) is taken by the first account, and when `/me` gives no answer nothing
is synced. `record_stars`, `open_map` and `set_setting` mark the save dirty and write the file at once
when they change something; `store()` sends it.

**The stored token is only as safe as `user://`.** `user://auth.cfg` is encrypted with a random key
kept in `user://install.key`, in the same folder. That keeps the token out of a casual look at the
file and out of a copy of `auth.cfg` alone, nothing more: anyone or anything that can read the
game's user folder (another program running as the same user, a backup, a rooted phone) can read
both files and use the token. The token can do what its scopes allow (`practice`, `progress:read`,
`spend`) until the learner revokes it in KanTanJi *Settings → Apps and tokens*. On the web no token
is stored by the game; it reads the page's own sign-in.

## Assets (`assets/`)

Every visual and sound is named by id in `assets/manifest.json`; scenes call
`Assets.texture(&"tower.archer.t2")`, `Assets.frames(&"yokai.kappa.walk")` (SpriteFrames),
`Assets.sound(&"sfx.taiko")`, `Assets.font(&"ui")`, `Assets.shader(&"palette")`. A missing id returns a
visible placeholder (magenta box, beep) and logs once, so scenes can be built before the art.

Ids to provide (at least):
- `tower.<id>.t1|t2|t3a|t3b` for archer, onmyoji, monk, miko; `tower.ruins`; `pad`, `pad.locked`
- `yokai.<kind>.walk` (SpriteFrames, 4–8 frames) for each kind; `yokai.shield` (overlay), `yokai.gold` (glow)
- `projectile.arrow|talisman|bell|light`, `fx.hit|shatter|ink|lightning|frost|fire|stun|heal` (textures for particles)
- `map.<id>.ground` (or a tileset), `map.prop.*` (bamboo, lantern, torii, rock, house, bridge), `shrine.base`, `shrine.<upgrade>`
- `ui.panel|button|button.pressed|icon.spirit|icon.life|icon.bamboo|icon.combo`, `charm.<id>`
- `font.ui` (Japanese-capable), `font.brush` (big kanji); `sfx.*`, `music.battle|shrine`
- shaders: `palette` (palette swap to the ink-and-paper palette), `washi` (paper overlay), `flash` (white hit flash), `dissolve` (ink death)

Palette (ink and paper): indigo night `#1f2a44`, washi `#f3ead8`, vermilion `#d8432e`,
bamboo `#5f8f3e`, gold `#e0b341`, ink `#22201d`, sakura `#f2b8c6`, frost `#9fd3e6`.

## Tests

- `tests/sim/`: every rule in DESIGN.md that matters has a test (shields cut damage 75 %, kanji link
  cracks families, missed words return with +1 layer, combo steps, stars, tower ruins and the
  yakuyoke charm). Balance check: a bot that answers everything right holds map 1; one that answers
  nothing loses by wave 4.
- `tests/input/`: every case in `data/romaji-fixtures.json`.
- `tests/api/`: request building and error mapping, against a fake transport (no network).
- `tests/game/`: `Tasks.for_action` follows the table; content files load and refer to real ids.
