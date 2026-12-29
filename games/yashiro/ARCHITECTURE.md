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

```gdscript
# Api (api.gd)
var base_url: String                         # web: the page's origin; phone: chosen at connect
var token: String                            # personal token, or the app's sign-in on the web
func request(method: int, path: String, body: Variant = null) -> Dictionary   # path under /api/ext/v1

# Connect (connect.gd) — the device-code flow, token kept in user://auth.cfg (encrypted with a device key)
signal connected
func is_connected_to_server() -> bool
func start(server: String, device_name: String) -> Dictionary   # {user_code, expires_in}
func poll_until_done() -> Dictionary                             # {status: "approved"|"expired"|"denied"}
func from_web_page() -> bool       # on the web: use the KanTanJi sign-in from localStorage if present
func sign_out() -> void

# Session (session.gd) — one per run
func start(size: int = 30) -> Array[ItemInfo]
func ask(item: String, skill: String, form: String) -> Dictionary     # the question (no key)
func prefetch(item: String, skill: String, form: String) -> void      # ask ahead; ask() returns it at once
func answer(question_id: String, option_id: String = "", text: String = "") -> Dictionary
func hint(item: String) -> Dictionary
func finish() -> Dictionary                                           # rewards, capped, balances

# Shop (shop.gd)
func catalogue() -> Dictionary                      # items with owned, balances; cached
func buy(item_id: String) -> Dictionary             # makes its own purchase_id
func use(item_id: String) -> Dictionary             # makes its own use_id
func owns(item_id: String) -> int

# SaveGame (save_game.gd) — local copy in user://save.json, synced with the server
var data: Dictionary
func load_save() -> void
func store() -> void                                # PUT; on 409 merges (max stars, union of maps) and retries
```

The game's app id is `yashiro`. Session start asks for skills `["meaning", "reading", "recall"]`,
forms `["choice", "typed"]`, mix `mixed`.

## Assets (`assets/`)

Every visual and sound is named by id in `assets/manifest.json`; scenes call
`Assets.texture(&"tower.archer.t2")`, `Assets.frames(&"yokai.kappa.walk")` (SpriteFrames),
`Assets.sound(&"sfx.taiko")`, `Assets.font(&"ui")`, `Assets.shader(&"palette")`. A missing id returns a
visible placeholder (magenta box, beep) and logs once, so scenes can be built before the art. The art
is generated by `assets/src/*.py` (rules in `assets/style.md`); `scenes/dev/art_showcase.tscn` shows
all of it, with a page of the board at phone size, the night map, the battle UI and the title.

The rest of the API:

```gdscript
Assets.has(&"tower.archer.t3a")       # is the id in the manifest; asks nothing, logs nothing
Assets.anchor(&"tower.archer.t2")     # Vector2: the ground point (or centre) in texture pixels
Assets.patch(&"ui.question.panel")    # [left, top, right, bottom] for a NinePatchRect; [] if not a panel
Assets.scene(&"particles.hit")        # PackedScene of a ready particle effect
Assets.font(&"latin")                 # Latin with Czech accents; see the fallback chain below
```

- **Placing a sprite**: `Sprite2D` with centered = false and offset = `-Assets.anchor(id)`, then
  position it at the ground point. Yokai face right; flip_h them for leftward paths.
- **Animations**: `Assets.frames(id)` gives SpriteFrames with one animation, named `"default"`, its
  fps and loop from the manifest. Use an `AnimatedSprite2D` with the same offset rule and
  `play(&"default")`. Frames entries have the anchor too.
- **Particles**: instance `Assets.scene(&"particles.<name>")` for hit, shatter, ink, lightning, frost,
  fire, stun, heal, gold. The root is a `Node2D` running `assets/fx/fx.gd`: it loops (lasting states
  such as frost, previews) unless you set `one_shot = true` before adding it to the tree, when it
  bursts once and frees itself. The shatter root also has `glyph = "…"`: the kanji that flies out of the
  burst. Children are `CPUParticles2D` only (web and Compatibility).
- **Fonts**: `font(&"ui")` (Noto Sans JP) for text, `font(&"brush")` (Yuji Syuku) for big kanji. Each
  falls back down the chain brush → ui → latin (`font.latin`, Noto Sans Latin), so Czech accents and
  rare kanji render without a scene asking for the latin face itself.

Ids, by what uses them:

- **Towers**: `tower.<id>.t1|t2|t3a|t3b` for archer, onmyoji, monk, miko; drawn at about 0.55 on the
  board (110–140 px tall). `tower.<id>.<tier>.idle` is its idle loop (4 frames at 5 fps: breathing,
  banners, glows); frame 0 is the still texture, so switch between them without a jump.
  `tower.ruins`; `pad`, `pad.locked`.
- **Yokai**: `yokai.<kind>.walk` (6 frames) for kappa, tengu, kitsune, hitodama, nopperabo, kamaitachi,
  oni, tsuchigumo. `yokai.<kind>.hurt`: show it for about 0.15 s on a hit, with the flash shader.
  `yokai.<kind>.death`: swap it in on a kill and tween the dissolve shader's progress 0 → 1 (it has
  no shadow or glow, which would smear). Both share the walk's canvas and anchor.
- **Shields**: `yokai.shield`, `yokai.shield.cracked`, `yokai.gold` (glow behind a faded word's
  yokai). Two or more layers are **stacked rings, each smaller**: one `yokai.shield` per layer, all
  centred on the same point (about 40 % of the yokai's height above its feet), layer i (0 = the
  outermost) at scale 1 − 0.14 · i. Only the outermost shows `yokai.shield.cracked`; breaking a
  layer removes the outermost ring. Scale the whole stack with the yokai (1.0 small, 1.6 boss).
- **Effects**: `projectile.arrow|talisman|bell|light`; particle textures
  `fx.hit|shatter|ink|lightning|frost|fire|stun|heal` (plus the soft `fx.smoke` and `fx.spark`).
- **Maps** (`content/maps/<id>.json`, ids bamboo_grove, mountain_pass, castle_town):
  `map.<id>.ground` is a 1024 px tile (manifest key "repeat"): a `TextureRect` with STRETCH_TILE, or
  texture_repeat. Paths are `map.path.dirt|stone`: a `Line2D` with texture_mode tile, texture_repeat
  enabled, round joints, width about 130. Props: `map.prop.bamboo|lantern|torii|rock|house|bridge`,
  and `map.prop.pine` and `map.prop.grass`.
- **Night** (a map with `"night": true`): a `CanvasModulate` of `#5a6894`; each lantern a
  `PointLight2D` with texture `light.point` (colour `#ffcf7a`, energy about 1.3, texture_scale 1.6)
  and `light.lantern` over it, drawn with a `CanvasItemMaterial` that is additive and unshaded.
  `map.fog` tiles both ways: a tiled `TextureRect` at about 55 % alpha, scrolled about 45 px/s and
  wrapped every 512 px. Give spirits (hitodama, foxfire, glows) an unshaded material too: they are
  light, and the night should not dim them.
- **Shrine**: `shrine.base`; the upgrades, named as in the shop catalogue,
  `shrine.torii|lanterns|komainu|sakura`; the rituals `shrine.ema|omikuji|saisen`.
- **HUD**: `ui.panel`, `ui.panel.dark`, `ui.button|button.pressed|button.secondary|button.disabled`
  (nine-patch), `ui.icon.spirit|life|bamboo|combo`, `charm.<id>` (the catalogue's charm ids).
- **Question sheet**: `ui.question.panel` (nine-patch washi card); four answer buttons
  `ui.question.answer`, its looks `ui.question.answer.pressed|right|wrong` (nine-patch; right and
  wrong carry a tick or a cross in the right margin); badges `ui.question.badge.a|b|c|d` at the
  left of each answer, the text after them.
- **Radial build menu** (centred sprites): `ui.radial.ring` around the pad, `ui.radial.slot` (or
  `ui.radial.slot.locked`) with `ui.radial.icon.<tower>` on it and `ui.radial.lock` over a tower
  not bought yet, `ui.radial.cost` under it (the number in washi on the right two thirds), and
  `ui.radial.cancel` in the middle.
- **Upgrade cards** (256 × 352, centred): `ui.card.<tower>.t2|t3a|t3b` show that tier's art in the
  window; write the name and price in the plain lower third. `ui.card.frame` is a nine-patch card
  without art; `ui.card.selected` goes over the chosen card.
- **Combo and wave**: `ui.combo.meter` and `ui.combo.fill` (nine-patch, the fill laid over the
  meter at the combo's width), `ui.combo.flame` (4 frames) beside them; `ui.banner.wave` (the wave
  name over it in washi, brush font); `ui.star.on|off`.
- **Title**: `title.background` (1920 × 1080, the top centre left quiet) and `title.logo`
  (centred, about y 240).
- **Sound and type**: `font.ui`, `font.brush`, `font.latin`; `sfx.*`, `music.battle|shrine`.
- **Shaders**: `palette` (palette swap to the ink-and-paper palette), `washi` (paper overlay), `flash`
  (white hit flash), `dissolve` (ink death).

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
