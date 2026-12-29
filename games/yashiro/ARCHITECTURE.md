# Yashiro — architecture

How the game is put together, so several people (or agents) can build parts of it at once. What
the game *is* lives in [DESIGN.md](DESIGN.md); the server contract in
[docs/ext-api.md](../../docs/ext-api.md). Change this file first when an interface changes.

Godot **4.8** (`.godot-version`), GDScript with static types everywhere (`var x: int`,
`func f() -> void`), the Compatibility renderer (web and older phones). Logical screen 1920×1080,
landscape, stretched (`canvas_items`, `expand`): other aspects grow the viewport, and scenes lay
out from its size (see "Scenes").

## Layout and owners

| Folder | What | Depends on |
| --- | --- | --- |
| `sim/` | The rules of a battle: pure `RefCounted` classes, no nodes, no I/O, no randomness except a seeded `RandomNumberGenerator`. Deterministic: the same inputs give the same events. | `content/` data (through `Rules`), `game/loadout.gd`, `game/tasks.gd` |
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
scale, rules `question_time_scale` 0.4 while a question is open) and calls `run.step()` once per step.

```gdscript
class_name Run extends RefCounted
# rules: the balance numbers (sim/rules.gd), Rules.current (installed by the Content autoload) when null.
static func create(map: Dictionary, items: Array[ItemInfo], loadout: Loadout, rng_seed: int,
		rules: Rules = null) -> Run
func step() -> Array[Dictionary]          # advance STEP seconds, return the events of that step

# Commands. Each returns "" on success or a reason key ("no_spirit", "cooldown", "not_owned", …).
# The scene calls them only after the matching question was answered right (see game/tasks.gd),
# or with without_question = true when Tasks.for_action returned {} (no word to spare).
func start_wave() -> String                                    # ends Prepare ("not_prepare", "over"); Prepare has no timer
func call_next_wave() -> String                                # see "Pacing" below
func can_call_next_wave() -> String                            # "" or not_wave, spawning, last_wave, over
func call_bonus() -> int                                       # the spirit call_next_wave() would pay now
# Prepare only ("not_prepare" during a wave):
func build(pad_id: String, tower_id: String, without_question: bool = false) -> String
func upgrade(tower_uid: int, branch: String = "", without_question: bool = false) -> String  # branch "a"/"b" for tier 3 ("need_branch" without one)
func repair(tower_uid: int, without_question: bool = false) -> String   # to full health; "full_health", "no_tower" for ruins
func reroll_next_wave() -> String                              # kitsune-men; "not_owned", "no_words"
# Any time:
func spend_focus() -> String                                   # when a break/boss answer is graded, right or wrong; "no_focus"
func break_shield(yokai_uid: int) -> String                    # one layer; also cracks families (needs no focus: it was spent on asking)
func break_failed(yokai_uid: int) -> void                      # a wrong break: the yokai heals to full (healed_full)
func cast(tower_uid: int, without_question: bool = false) -> String  # needs a full charge; ×combo, ×1 without a question
func charge(tower_id: String, amount: float) -> void           # amount ×combo ×quick mind, every tower of that id not cooling down
func answered(right: bool) -> void                             # feeds the focus combo (charges nothing itself)
func asked_about(item: String) -> void                         # count every question asked of the server
func mark_missed(item: String) -> void                         # after a wrong break: returns next wave, +1 layer
func place_charm(charm_id: String, target: String) -> String   # see "place_charm targets"
func cooldown(action: String, key: String, seconds: float) -> void   # key: pad id (build) or tower uid (upgrade, repair)
func cooldown_left(action: String, key: String) -> float  # seconds left, 0 when none
func has_cooldowns() -> bool

# Read-only state for drawing (no setters from outside):
var phase: StringName            # &"prepare", &"wave", &"won", &"lost"
var wave: int                    # 1-based, the wave being prepared or fought
var waves_total: int
var lives: int
var max_lives: int
var spirit: int
var combo: float                 # 1.0, 1.5, 2.0, 3.0
var yokai: Array[Yokai]          # alive and on the board
var towers: Array[Tower]         # ruins included (ruined = true)
var time: float                  # battle seconds
var stars: int                   # set when won
var map_id: String
var charms_left: Dictionary      # charm id → copies (ofuda: uses) still to place
var stats: Dictionary            # shields_broken, towers_lost, abilities_cast, kills, leaked, right, wrong, spirit_earned
var asked: Dictionary            # item → questions asked this session; pass it to Tasks.for_action
var focus: float                 # break charges, fractional while one regenerates
var focus_max: int               # rules focus_max, +2 per suzu
var fireworks_left: float        # seconds of the festival's fireworks still lighting the board
var blizzard_left: float         # seconds of the snowy temple's blizzard still cutting range
func can(action: String, key: String, without_question: bool = false) -> String   # "" if allowed now
func build_cost(tower_id: String, without_question: bool = false, pad_id: String = "") -> int  # pad_id: ruins there cost half
func upgrade_cost(uid: int, branch: String = "", without_question: bool = false) -> int
func repair_cost(tower_uid: int, without_question: bool = false) -> int
func focus_ready_in() -> float   # seconds to the next whole charge, 0 when one is ready
func reach(t: Tower) -> float    # the tower's range now (a blizzard cuts it)
func preview() -> Array          # cards of the composed wave, as in wave_prepare
func questions_left(item: String) -> int
func layers_ahead(item: String) -> int   # shield layers the word still has to lose (board, composed wave, planned waves)
func path_position(distance: float, path_index: int) -> Vector2   # logical pixels
func path_length(path_index: int) -> float
func path_count() -> int
func progress(y: Yokai) -> float          # 0..1 along its path
func pads() -> Dictionary                 # pad id → Vector2
func find_yokai(uid: int) -> Yokai
func find_tower(uid: int) -> Tower
func tower_on(pad_id: String) -> Tower
func leading_yokai() -> Yokai
func item_info(item: String) -> ItemInfo
func items() -> Array[ItemInfo]
func planned_words(number: int) -> PackedStringArray
func scouting_words() -> PackedStringArray   # the next wave's words: the composed one while preparing
func weakest_words() -> PackedStringArray    # missed this run first, then by standing
func was_missed(item: String) -> bool
func combo_window() -> float
func link_crack() -> float
func wish_fulfilled(wish_id: String) -> bool # an ema wish, judged on a won run
```

`can()` keys: `build` → `"pad"` or `"pad:tower"`, `upgrade` → `"uid"` or `"uid:branch"`,
`repair`, `break` and `cast` → `"uid"`. `can("break")` says whether a break may be **asked** now,
so it also needs a focus charge. Reasons: `over`, `not_prepare`, `cooldown`, `no_pad`, `occupied`,
`unknown_tower`, `not_owned`, `no_spirit`, `no_tower`, `max_tier`, `unknown_branch`, `no_target`,
`no_shield`, `no_focus`, `full_health`, `not_charged`, `unknown_action` (English and Czech for
the new ones in `i18n/rules.csv`, keys `reason.*`).

`place_charm` targets, by the charm's `where` in `charms.json`: `tower` → a tower uid as text
(`"7"`); `pad` → a pad id (morijio); `path` → `"path_index:distance"` (shimenawa, `"0:640"`);
`yokai` → a yokai uid as text (ofuda, one use each). `shrine` charms (gakugyō, omiki) act from the
start and return `automatic` (suzu, kaeshi-fuda too); `wave` (kitsune-men) rerolls the coming wave
as `reroll_next_wave()` does, the target is ignored. Reasons: `over`, `not_owned`, `no_tower`,
`already`, `no_pad`, `no_path`, `no_target`, and the reroll's.

`Yokai`: `uid, item, kind (StringName: kappa/tengu/kitsune/hitodama/nopperabo/oni/kamaitachi/tsuchigumo/
yurei/rokurokubi/karakasa/nurikabe/jorogumo/kumo), path_index, distance, position, hp, max_hp, shield_layers,
cracked (0..1), statuses (Dictionary name → seconds), gold (faded), illusion, hidden (a night kind: kitsune,
hitodama), modifiers (warded/swift/splitting), leads (missed word), resist {physical, spirit, area} (0..1),
phase_left (yūrei: tower shots still to pass through), threat_target / threat_left (the tower it is
about to strike and the seconds left, 0 when none)`. `is_boss()`: oni, tsuchigumo, jorōgumo.
Spiderlings (`kumo`) have `item == ""`.
`Tower`: `uid, tower_id, pad_id, position, tier (1..3), branch ("", "a", "b"), hp, max_hp, charge (0..1),
cooldown_left (ability), damage_type (&"physical" | &"spirit"), charms, ruined, webbed_by (spider uid,
0 when free), stats (the tier's numbers, overlaid by the branch's)`.
`ItemInfo`: `item, standing, kind, level, families: PackedStringArray` (straight from the session's
items, see ext-api.md "Traits").

**Events** are dictionaries with a `type` and fields, emitted in order:
- wave flow: `wave_prepare {wave, preview: [{kind, item, layers, count}]}` (the composed
  wave, so exactly what will spawn; again after a reroll), `wave_start {wave}`,
  `wave_called {wave, bonus}` (before its `wave_start`), `wave_rerolled {wave}`, `wave_cleared {wave}`,
  `won {stars}`, `lost {}`, `revived {lives}` (kaeshi-fuda), `fireworks {seconds}`,
  `blizzard {seconds, range_cut}`
- yokai: `spawn {uid}`, `hit {uid, damage, shielded, resisted, damage_type, resisted_by}` (`shielded`: the shield cut this hit;
  `resisted`: the share the damage type and area resist removed; `damage_type`: physical, spirit or
  "" for an untyped hit; `resisted_by`: the damage type or `area`, whichever resistance was larger;
  a yūrei's passed shot is
  `damage 0, resisted 1, phased true`), `shield_broken {uid, layers_left, spirit}`,
  `shield_regrown {uid, layers}` (warded), `shield_spent {uid, layers_left}` (its word ran out of
  questions), `cracked {uid, by_uid, family}`, `healed_full {uid}` (a missed break),
  `hopped {uid}` (karakasa), `killed {uid, spirit}`, `leaked {uid, lives_left, kind, wave}`
- towers: `built {tower_uid, pad_id, tower_id, rebuilt, cost, without_question}`,
  `upgraded {tower_uid, tier, branch, cost, without_question}`, `shot {tower_uid, target_uid, projectile}`,
  `tower_threat {tower_uid, by_uid, seconds}` (a strike is coming in `seconds`),
  `threat_cancelled {tower_uid, by_uid}` (the striker was held, killed or leaked first),
  `repaired {tower_uid, hp}`,
  `tower_hit {tower_uid, damage, by_uid}`, `tower_destroyed {tower_uid, saved_by}` (`saved_by` is the
  charm id that burned up instead, or ""), `tower_webbed {tower_uid, by_uid}`, `tower_unwebbed {tower_uid}`,
  `ability {tower_uid, ability}` (a cast, or the bonshō toll `bonsho_toll`)
- shrine: `combo {value}`, `focus {value, max}` (spent, or a whole charge back), `spirit {value, delta}`,
  `healed {lives, by_tower}` (kagura suzu),
  `charm_placed {charm, target}`, `charm_used {charm, lives}` (omiki)

The scene draws from events plus state; it never changes state itself.

**Which yokai a word becomes** (`sim/spawner.gd`, from DESIGN.md "Yokai"): `kind` → kappa (noun),
tengu (verb), kitsune (adjective), other → kappa; standing `known` → hitodama swarm,
`new` → nopperabō, `faded` → `gold = true`, `often_missed` → the wave's `boss_kind` (default oni;
waves with `boss` promote the weakest word to it; the last wave's boss is the map's `final_boss`,
with `final_boss_layers` when set). Elites (kamaitachi) take ordinary words from the back of the
wave, `specials` from the front; a new word keeps its nopperabō. Missed words lead the next wave
with +1 layer. Level sets health. The wave plan (which words each wave carries) is fixed at the
start; each wave is composed when its Prepare begins (or when it is called), and spawns from that
list. A map's `wave_table` replaces `waves.json` for it (`Spawner.waves_for(map, rules)`).

**Pacing** (DESIGN.md "Changes after the first play test"). Prepare waits for `start_wave()`.
Once every yokai of a wave has spawned, `call_next_wave()` composes the next one and starts it at
once, for `call_bonus_base + call_bonus_per_wave × its number` spirit; the earlier wave's yokai stay,
and only the wave cleared last pays `wave_clear_spirit` and the kagura heal. Focus: `focus_max` (3)
charges, one back every `focus_regen_seconds` (8), or `focus_combo_regen_seconds` (6) at a combo of
`focus_combo_at` (×2) or more; long dawn takes 0.5 s off both per rank. A cast empties the charge of
**every** tower of that type and starts the ability's `cooldown` for all of them (one task charges
the whole type, so several archers are one kaburaya); a tower built meanwhile joins the cooldown.
Tower prices: `cost × (1 + cost_growth)^n`, n = standing towers of the type (rounded; ruins do not
count); repairs `missing share × cost × repair_cost_factor`.

**Danger to towers.** A striker (oni `club`, rokurokubi `neck`) picks the nearest tower in range,
emits `tower_threat` and lands `windup` seconds later; a stun, bind or seal in the meantime calls
it off (`threat_cancelled`), and the rokurokubi stands still while winding up. A kamaitachi is
warned of once per tower when its path brings it within `slash.range` in the next `slash.warn`
seconds. Map events run on the wave's clock: `fireworks {first, every, seconds}` reveal hidden
yokai (as an ōnusa does) while `fireworks_left > 0`; `blizzard {waves, first, every, seconds,
range_cut}` cuts every tower's `reach()` in the listed waves; `ice` patches `{path, from, to, slow}`
(path distances) slow yokai on them. A nurikabe keeps every yokai behind it on its path behind it
(`wall.gap`); jorōgumo lays `brood.count` spiderlings every `brood.every` s, up to `brood.max`.

**The question budget.** The server takes `Tasks.MAX_PER_ITEM` (6) questions per item. The scene
calls `asked_about(item)` for every question it asks and passes `run.asked` to `Tasks.for_action`.
A yokai never carries more layers than its word has questions left: waves are composed within it,
spawns are capped, and a wrong break that uses the last question spends the shield
(`shield_spent`). See "Which question an action asks" for how the rest is kept for breaks.

`sim/bot.gd` plays whole runs with a policy (perfect, typical, no_break, lazy) for the balance
tests and `sim/balance.gd`; `sim/rules.gd` holds the parsed content (`Rules.current`). The bot keeps
the limits: it repairs, builds and upgrades only in Prepare (the purchase adding most damage per
second per spirit, against the coming wave's resistances, on pads weighed by the path they cover),
then starts the wave; it spends focus on every break it asks and calls `break_failed` and
`mark_missed` on a miss; the perfect player calls the next wave early when the board is calm and
it has little to spend. Its report adds `tiers`, `empty_pads`, `income` and a `timeline`.

## Content (`content/`, owned by the sim)

Balance lives in JSON, read by `Content` (which checks every id and number at startup and
installs `Rules.current`; `Content.errors` lists what is wrong). Units: logical pixels, seconds, spirit.

- `rules.json`: run-wide numbers: `start_spirit, start_lives, shield_cut,
  combo_steps [4], combo_window, link_crack [base, rank 1, 2, 3], stars {two, three},
  wave_clear_spirit, missed_extra_layers, rebuild_cost_factor, repair_cost_factor, answer_charge,
  passive_charge, gold_break_mult, ward_regrow_seconds, swift_speed, night_hidden_damage,
  splitting {count, hp_fraction}, wrong_cooldown, no_question_cost_mult, focus_max,
  focus_regen_seconds, focus_combo_regen_seconds, focus_combo_at, call_bonus_base,
  call_bonus_per_wave, question_time_scale, calm_time_scale` (the battle's speed while a question is
  open, read by `GameSettings.question_scale()` and by the balance bot's clock). (`prepare_seconds`
  is gone: Prepare has no timer.)
- `towers.json`: `{"archer": {"cost": 50, "cost_growth": 0.25, "damage_type": "physical", "hp": 100,
  "projectile": "arrow", "task": {"skill": "reading", "form": "choice"},
  "tiers": [{"damage": 9, "rate": 1.4, "range": 250, "upgrade_cost": 0}, {…}],
  "branches": {"a": {"id": "tametomo", "upgrade_cost": 120, …stats}, "b": {"id": "hamaya", …}},
  "ability": {"id": "kaburaya", "effect": "push", "status": "push", "seconds": 1.5, "charge_per_answer": 0.15,
  "cooldown": 25, …},
  "shop_item": null}, …}`. Two tiers; tier 3 is a branch. Branch stats overlay the tier-2 ones
  (`splash`, `stun`, `pierce_cracked`, `boss_mult`, `targets`, `cracked_mult`, `chain`, `slow`,
  `stun_every`, `ignore_shield`, `reveal`, `spirit_mult`, `aura_damage`, `aura_charge`,
  `heal_per_wave`, …). Ability effects:
  `push`, `bind_area`, `bind_leading`, `sun`. `shop_item` names the catalogue id that unlocks it
  (`"tower.monk"`), or null if free.
- `yokai.json`: per kind: `hp_base, hp_per_level, speed, shield_layers, resist {physical, spirit,
  area}, lives, kill_spirit, break_spirit, traits{illusion | club {range, windup, interval, damage} |
  slash {range, damage, warn} | web | phase {passes} | neck {range, windup, interval, damage} |
  hop {every, distance} | wall {gap} | brood {every, count, max}}` (hitodama also `swarm, swarm_gap`).
- `charms.json`: per charm id (matching the catalogue): `where` (tower, shrine, yokai, path, pad,
  wave) and its `effect` numbers (suzu `focus`, kaeshi-fuda `revive_lives`, kitsune-men `rerolls`).
- `talents.json`: per talent id: `ranks` and `per_rank` numbers (`start_spirit`, `lives`, `charge`,
  `focus_regen`, `charm_slots`; kanji resonance reads `rules.json` `link_crack`).
- `rituals.json`: `saisen {shop_item: "offering.saisen", bamboo, spirit}`, `omikuji {fortune id →
  {spirit | yokai_speed}}`, `ema {wish id → {stat, at_least | at_most}}` (stat from `Run.stats`).
- `waves.json`: `{"waves": [{"wave", "words", "spacing", "hp_scale", "max_bosses", "boss",
  "boss_kind", "elites", "specials": {kind: count}, "modifiers": {name: chance}}, …]}`, 8 waves.
  Waves 1–2 must have no boss (`max_bosses: 0`, no `boss`) in every table, checked by `Content`.
  `specials` may name yurei, rokurokubi, karakasa, nurikabe, kamaitachi.
- `maps/<id>.json`: `{"id": "bamboo_grove", "paths": [[[x, y], …], …], "spawn_paths": [0, 1],
  "flying_path": 1, "pads": [{"id": "p1", "x": …, "y": …}], "shrine": [x, y], "waves": 8,
  "night": false, "unlock_after": null, "final_boss": "oni" | "tsuchigumo" | "jorogumo",
  "final_boss_layers": 3, "wave_table": [8 waves as in waves.json], "fireworks": {…}, "blizzard": {…},
  "ice": [{…}], "bridges": [[[x, y], [x, y]], …]}`. `spawn_paths` (default `[0]`) are the paths waves
  alternate over; tengu take `flying_path` when set; drawing-only keys: `bridges`, `lanterns`,
  `stalls` (festival), `walls` (Rashōmon). 8–10 pads, all above the HUD strip (y ≤ 900).
  Maps in unlock order: bamboo_grove, mountain_pass, castle_town, festival_night, snow_temple,
  rashomon.

The shop catalogue (prices, what exists) is **not** here: it is the server's
`data/game-catalogs/yashiro.json`, fetched with `GET /apps/yashiro/shop`. Content refers to its ids;
`Content.validate(rules, maps, catalogue_ids)` checks them, and the tests pass it the catalogue
file's ids (the game never reads that file).

## Which question an action asks (`game/tasks.gd`)

```gdscript
class_name Tasks extends RefCounted
const MAX_PER_ITEM: int = 6
# → {"skill": "meaning", "form": "choice", "item": "word:…"} or {} when no word fits.
static func for_action(action: StringName, run: Run, context: Dictionary, asked: Dictionary) -> Dictionary
static func charges(question: Dictionary) -> Dictionary   # tower id → charge for Run.charge after a right answer
static func boss_stage(y: Yokai) -> int                  # 1 (reading) while > 1 layer, 2 (meaning) for the last
static func can_ask(item: String, asked: Dictionary) -> bool
static func reserve(run: Run, item: String) -> int       # questions kept for the word's shields
static func spare(run: Run, item: String, asked: Dictionary) -> int
```

Actions: `&"break"` (context `{yokai_uid}`), `&"build"` (`{pad_id, tower_id}`), `&"upgrade"`
(`{tower_uid}`; tier 2 → reading choice, tier 3 → reading typed), `&"repair"` (`{tower_uid}`,
meaning choice, a next-wave word like build), `&"cast"` (`{tower_uid}`, the tower's `task`),
`&"boss"` (stage 1 reading choice while more than one layer is left, stage 2 meaning choice). The table is
DESIGN.md "Actions and their tasks". `asked` is `run.asked`.

Which word: a break or boss question asks the yokai's own word while the server still takes one.
Every other question takes only a word with questions to **spare**: 6 − asked − reserve, where the
reserve is the word's `layers_ahead` plus one for a likely miss. Build and tier 2 take the least
asked such word of the next wave, then of the weakest; tier 3 the first in `weakest_words()`
order; a cast the leading yokai's word, then as build. `{}` from build, upgrade or cast means: do
it with `without_question = true` (double spirit, or a cast at ×1).

After a right answer the scene calls `run.answered(true)`, then `run.charge(id, amount)` for each
entry of `Tasks.charges(question)`: every tower type gets `answer_charge`, the type whose own task
it was also its `charge_per_answer`. After a wrong one, `run.answered(false)`, and for a break
`run.mark_missed(item)` and `run.break_failed(uid)`, for build/upgrade/repair
`run.cooldown(action, key, rules "wrong_cooldown")`. A break or boss question needs a whole focus
charge to be asked (refuse the tap with `no_focus`; show `run.focus_ready_in()`) and calls
`run.spend_focus()` when its answer is graded, right or wrong (`BattleActions.settle`): a request
that fails or a question closed with the cross costs no charge.

### Additions after the first play test (contract for the next builders)

See DESIGN.md "Changes after the first play test". New and changed members of `Run`:

```gdscript
func start_wave() -> String              # only in &"prepare"; Prepare no longer counts down
func call_next_wave() -> String          # in &"wave" once every yokai of it has spawned; bonus spirit
var focus: float                         # charges, fractional while regenerating
var focus_max: int
func spend_focus() -> String             # called when a break question is asked; "" or "no_focus"
func focus_ready_in() -> float           # seconds to the next whole charge
func break_failed(yokai_uid: int) -> void   # a wrong break: heal to full (event healed_full)
func repair(tower_uid: int, without_question: bool = false) -> String   # Prepare only
func repair_cost(tower_uid: int) -> int
func reroll_next_wave() -> String        # kitsune-men, Prepare only
func build_cost(tower_id: String, without_question: bool = false) -> int   # rises per tower of the type
# build/upgrade/repair return "not_prepare" during a wave.
# Tower gains: cooldown_left (ability), damage_type (&"physical" | &"spirit").
# Yokai gains: resist {physical, spirit, area}; new kinds yurei, rokurokubi, karakasa, nurikabe,
# jorogumo, kumo (spiderling: no shield, no item — item is "").
```

New events: `healed_full {uid}`, `focus {value, max}`, `tower_threat {tower_uid, by_uid, seconds}`
(before an attack lands), `repaired {tower_uid, hp}`, `wave_called {wave, bonus}`,
`wave_rerolled {wave}`, `revived {lives}`, `fireworks {seconds}` (festival map),
`blizzard {seconds, range_cut}` (snowy temple). `hit` gains `resisted` (0..1, the share removed by
the damage type) and `damage_type`.

New `Tasks` action: `&"repair"` (meaning, choice, a next-wave word).

New content: map files `festival_night`, `snow_temple`, `rashomon` (`unlock_after` chains
castle_town → festival_night → snow_temple → rashomon); `towers.json` per tower `damage_type`,
`ability.cooldown`, `cost_growth`; `yokai.json` per kind `resist` and the new kinds; `waves.json`
or per-map wave tables gain `specials` (yokai kinds for special slots); charms `charm.suzu`,
`charm.kaeshi_fuda`, `charm.kitsune_men`.

New asset ids: `yokai.<yurei|rokurokubi|karakasa|nurikabe|jorogumo|kumo>.walk` and `.hurt`;
`map.<festival_night|snow_temple|rashomon>.ground` with props (`map.prop.stall`,
`map.prop.lantern_string`, `map.prop.snow_temple`, `map.prop.ice`, `map.prop.gate_rashomon`,
`map.prop.wall`); `particles.fireworks`, `particles.snow`, `particles.rain`;
`tower.<id>.<tier>.attack` (SpriteFrames); `ui.focus.on|off`, `ui.cooldown`, `ui.threat`,
`ui.damage.physical|spirit|area`, `ui.card.info`, `ui.label.new`, `ui.button.start_wave`;
`charm.suzu|kaeshi_fuda|kitsune_men`; `shrine.shelf`; `title.layer.0..3` (parallax).

Translations: each builder keeps its strings in its own CSV under `i18n/` (`strings.csv`,
`client.csv`, `battle.csv`, `meta.csv`, `rules.csv`); every `i18n/*.csv` is loaded.

#### As built, and where it differs from the contract above

The sim, content and tasks sections above describe the final interface, and the scenes call it
directly. Differences from the contract, on purpose:

- `build_cost(tower_id, without_question = false, pad_id = "")`: the contract's two arguments
  plus an optional pad, because rebuilding ruins still costs half (DESIGN "Towers").
- `repair_cost(tower_uid, without_question = false)`: a second argument for the doubled price
  without a question, like `upgrade_cost`.
- `prepare_left` and `rules.json` `prepare_seconds` are gone, and `wave_prepare` has no `seconds`.
- Ability cooldowns are shared by the tower type (see "Pacing"); `Tower.cooldown_left` is still
  per tower.
- Extra members: `can_call_next_wave()`, `call_bonus()`, `reach(t)`, `fireworks_left`, `blizzard_left`; extra
  events `threat_cancelled`, `hopped`; extra fields `shield_broken.spirit`, `hit.phased`, `hit.damage_type`.
- The **long dawn** talent (+3 s Prepare) means nothing without a Prepare timer: it now makes focus
  come back 0.5 s sooner per rank (`per_rank.focus_regen`), and its card says so.
- `SaveGame.set_value(key, value)` stores the shrine's next-run state and `help_seen`.
- Battle-side drawing of the new maps: `Board` lays ice along `{path, from, to}` stretches, stalls
  and walls where the map lists them, a decor set per map (`Board.PROPS`), sway loops for trees,
  `map.prop.flight` marks along a flying route, and on a night map a light at every
  `Assets.lights()` point of a glowing prop; `BoardWeather` adds Rashōmon's rain.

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
signal question_requested(item: String)        # a question is about to be sent (ask or prefetch)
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
func record_stars(map_id: String, stars: int) -> void   # these four write user://save.json at once
func open_map(map_id: String) -> void
func set_setting(key: String, value: Variant) -> void
func set_value(key: String, value: Variant) -> void    # any other key (shrine, help_seen); this device wins a merge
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

**One session at a time.** Every `start()` and every finish that ends the session bumps a
generation. A reply that comes back for an older generation (a prefetch, a question's count given
back, a `finish()`) leaves the current session alone: a late finish never ends the next run.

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
is synced. `record_stars`, `open_map`, `set_setting` and `set_value` mark the save dirty and write the file at once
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
`Assets.still(id)` (a texture, or an animation's first frame, for cards and shelves),
`Assets.sound(&"sfx.taiko")`, `Assets.font(&"ui")`, `Assets.shader(&"palette")`. A missing id returns a
visible placeholder (magenta box, beep) and logs once, so scenes can be built before the art. The art
is generated by `assets/src/*.py` (rules in `assets/style.md`); `scenes/dev/art_showcase.tscn` shows
all of it, with a page of the board at phone size, the night map, the battle UI and the title, and
pages for the art added after the first play test (new yokai with their shield rings, tower
attacks, the three new maps with their weather, the new HUD pieces, the charm shelf, the title's
parallax).

The rest of the API:

```gdscript
Assets.has(&"tower.archer.t3a")       # is the id in the manifest; asks nothing, logs nothing
Assets.anchor(&"tower.archer.t2")     # Vector2: the ground point (or centre) in texture pixels
Assets.patch(&"ui.question.panel")    # [left, top, right, bottom] for a NinePatchRect; [] if not a panel
Assets.scene(&"particles.hit")        # PackedScene of a ready particle effect
Assets.font(&"latin")                 # Latin with Czech accents; see the fallback chain below
Assets.shield_center(&"yokai.oni.walk")  # Vector2: where its shield rings centre, in texture pixels
Assets.shield_radius(&"yokai.oni.walk")  # float: the outermost ring's radius there (0 if none)
Assets.lights(&"map.prop.stall")      # PackedVector2Array: a glowing prop's light sources, texture pixels
Assets.shelves(&"shrine.shelf")       # Array[Rect2]: each board's top surface (zero height)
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
  burst. Children are `CPUParticles2D` only (web and Compatibility). `particles.fireworks` is the
  festival's sky: six bursts in the palette's colours spread over about 1300 × 400 px above its root;
  looping they go off one after another; as a one-shot (on a fireworks event) they fire as one
  volley.
  `particles.snow` and `particles.rain` are weather: a band 2600 px wide falling about 1100 px
  below the root, full from the first frame; put the root at the top centre of the screen.
- **Fonts**: `font(&"ui")` (Noto Sans JP) for text, `font(&"brush")` (Yuji Syuku) for big kanji. Each
  falls back down the chain brush → ui → latin (`font.latin`, Noto Sans Latin), so Czech accents and
  rare kanji render without a scene asking for the latin face itself.

Ids, by what uses them:

- **Towers**: `tower.<id>.t1|t2|t3a|t3b` for archer, onmyoji, monk, miko; drawn at about 0.55 on the
  board (110–140 px tall). `tower.<id>.<tier>.idle` is its idle loop (4 frames at 5 fps: breathing,
  banners, glows); frame 0 is the still texture, so switch between them without a jump.
  `tower.<id>.<tier>.attack` is one shot (4 frames at 12 fps, plays once, the tower's canvas and
  anchor): wind-up, release, follow-through, settle. Launch the projectile on frame 1 (the
  release), then go back to the idle loop. `tower.ruins`; `pad`, `pad.locked`.
- **Tower health**: once a tower is damaged, `ui.health.back` with `ui.health.fill` laid over it
  at the health's width (nine-patches, about 76 × 22 over the tower's head); swap in
  `ui.health.danger` while a strike is coming (a tower_threat event) or below a third. `ui.threat` floats
  over the tower being aimed at, and the tower flashes (flash shader) when hit.
- **Yokai**: `yokai.<kind>.walk` (6 frames) for kappa, tengu, kitsune, hitodama, nopperabo, kamaitachi,
  oni, tsuchigumo, yurei, rokurokubi, karakasa, nurikabe (a wall, on a 160 px canvas with the feet
  at (80, 150)), jorogumo (on the boss canvas) and kumo (the spiderling, small and fast).
  `yokai.<kind>.hurt`: show it for about 0.15 s on a hit, with the flash shader.
  `yokai.<kind>.death`: swap it in on a kill and tween the dissolve shader's progress 0 → 1 (it has
  no shadow or glow, which would smear). Both share the walk's canvas and anchor.
  Two kinds have one more pose, played once in place of the walk: `yokai.rokurokubi.strike`
  (5 frames, its neck flung up and forward about 140 px to hit a tower; a 256 px canvas with the
  feet at (64, 246), so flip it toward a tower on the left) and `yokai.karakasa.hop` (5 frames:
  crouch, the canopy opening, the glide, landing; the scene raises the sprite along the hop's arc
  itself).
- **Shields**: `yokai.shield`, `yokai.shield.cracked`, `yokai.gold` (glow behind a faded word's
  yokai). Two or more layers are **stacked rings, each smaller**: one `yokai.shield` per layer, all
  centred on the yokai's own shield centre, layer i (0 = the outermost) at scale 1 − 0.14 · i.
  Every walk entry names that centre and the outer ring's radius, fitted to the silhouette
  (manifest keys "shield" and "shield_radius", read with `Assets.shield_center` and
  `Assets.shield_radius`): put the rings at the centre minus the anchor, from the feet (mirror x
  when the sprite is flipped), and scale the outer ring by the yokai's radius over the ring art's
  own (`yokai.shield` names its radius too), times the yokai's drawing scale. Only the outermost
  shows `yokai.shield.cracked`; breaking a layer removes the outermost ring.
- **Effects**: `projectile.arrow|talisman|bell|light`; particle textures
  `fx.hit|shatter|ink|lightning|frost|fire|stun|heal` (plus the soft `fx.smoke` and `fx.spark`, and
  `fx.firework|snow|rain` for the scenes above).
- **Maps** (`content/maps/<id>.json`, ids bamboo_grove, mountain_pass, castle_town, festival_night,
  snow_temple, rashomon):
  `map.<id>.ground` is a 1024 px tile (manifest key "repeat"): a `TextureRect` with STRETCH_TILE, or
  texture_repeat. Paths are `map.path.dirt|stone|snow`: a `Line2D` with texture_mode tile, texture_repeat
  enabled, round joints, width about 130. Props: `map.prop.bamboo|lantern|torii|rock|house|bridge`,
  and `map.prop.pine` and `map.prop.grass`. Props stand on their bottom centre; the flat ground
  pieces (`map.prop.ice`, `map.prop.flight`) are anchored at their centre.
  - Summer festival (night, dirt paths): `map.prop.stall` (a food stall), `map.prop.lantern_string`
    (lanterns on a rope between two poles, to span a path), `map.prop.yagura` (the drum tower, one
    per map), `map.prop.chochin` (a big lantern on a pole), with `particles.fireworks` overhead.
  - Snowy temple (snow paths): `map.prop.snow_temple`, `map.prop.toro_snow` (a lit stone lantern
    under snow), `map.prop.pine_snow`, `map.prop.ice` (on the path where yokai slow down), with
    `weather.snow` or `particles.snow` during a blizzard.
  - Rashomon (stone paths): `map.prop.gate_rashomon` (the gate, one per map), `map.prop.wall`,
    `map.prop.dead_tree`, `map.prop.crow`, `map.prop.flight` repeated along the flying route, with
    `weather.rain` or `particles.rain`.
  - A prop that glows lists its lights (manifest key "lights", read with `Assets.lights`): put a
    night map's `PointLight2D` and `light.lantern` halo at each (the stall, lantern string, yagura,
    chochin, stone lanterns and the shrine's lanterns).
  - **Motion**: `map.prop.bamboo.sway`, `map.prop.pine.sway` and `map.prop.pine_snow.sway` are
    4-frame loops at 4 fps whose frame 0 is the still prop (start each at a random frame).
    `map.water` is a seamless 256 px tile that also loops in time (6 frames, "repeat"): an
    `AnimatedSprite2D` or a `TextureRect` whose texture is swapped per frame, tiled under bridges
    and ponds. `weather.rain` and `weather.snow` tile both ways like `map.fog`: scroll rain about
    (−120, 900) px/s and snow about (20, 60) px/s at 50–70 % alpha.
- **Night** (a map with `"night": true`): a `CanvasModulate` of `#5a6894`; each lantern a
  `PointLight2D` with texture `light.point` (colour `#ffcf7a`, energy about 1.3, texture_scale 1.6)
  and `light.lantern` over it, drawn with a `CanvasItemMaterial` that is additive and unshaded.
  `map.fog` tiles both ways: a tiled `TextureRect` at about 55 % alpha, scrolled about 45 px/s and
  wrapped every 512 px. Give spirits (hitodama, foxfire, glows) an unshaded material too: they are
  light, and the night should not dim them.
- **Shrine**: `shrine.base`; the upgrades, named as in the shop catalogue,
  `shrine.torii|lanterns|komainu|sakura`; the rituals `shrine.ema|omikuji|saisen`. The shop's
  background is `shrine.shelf` (1600 × 1000, an alcove with two boards); `Assets.shelves` gives
  each board's top surface, and charms stand on it.
- **Charms**: `charm.<id>` for the catalogue's charm ids, including `charm.suzu`,
  `charm.kaeshi_fuda` and `charm.kitsune_men`. Drawn large (256 × 320, standing on (128, 300),
  its anchor) to show big on the shelf; scale to about 0.3 for the HUD's charm slot.
- **HUD**: `ui.panel`, `ui.panel.dark`, `ui.button|button.pressed|button.secondary|button.disabled`
  (nine-patch), `ui.icon.spirit|life|bamboo|combo`.
- **Play-test additions**: focus charges as a row of `ui.focus.on` and `ui.focus.off` pips (64 px);
  `ui.cooldown` is the ring for a radial `TextureProgressBar` over an ability badge (once dim
  under, once full as the progress); `ui.damage.physical|spirit|area` (64 px) are the damage-type
  icons of an info card; `ui.card.info` is the info card (nine-patch, the name in its vermilion
  header, an *i* seal in the corner); `ui.label.new` is the gold tag over a nopperabō (nine-patch,
  its text written by the scene); `ui.button.start_wave` and `ui.button.start_wave.pressed` are the
  big Start wave button (nine-patch with a taiko drum in the left margin, the label on the right).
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
  (centred, about y 240). For parallax, `title.layer.0|1|2|3` replace the background: 2400 × 1080
  each (the middle 1920 is the composition), from the back: the moonlit sky (opaque), the far
  mountains, the shrine on its hill with the torii and yokai, and the foreground bamboo and
  lanterns. Centre them and move layer i by about (i + 1) / 4 of the drift.
- **Sound and type**: `font.ui`, `font.brush`, `font.latin`; `sfx.*`, `music.battle|shrine`.
- **Shaders**: `palette` (palette swap to the ink-and-paper palette), `washi` (paper overlay), `flash`
  (white hit flash), `dissolve` (ink death).

Palette (ink and paper): indigo night `#1f2a44`, washi `#f3ead8`, vermilion `#d8432e`,
bamboo `#5f8f3e`, gold `#e0b341`, ink `#22201d`, sakura `#f2b8c6`, frost `#9fd3e6`.

## Scenes (`scenes/`)

`main.gd` swaps one screen at a time (title → connect → maps → battle → results, and the shrine);
each screen's root is a `Control` sized to the viewport. Every menu screen (title, connect, maps,
shrine, results, and the help overlay) places its parts with a static `layout_rects(size)` and
runs it again on the viewport's `size_changed`; `tests/scenes/test_screen_layout.gd` checks that
the parts stay on screen and apart at 1920×1080, 2400×1080 and 1920×1440. A wrapping `Label` gets
its width from the layout (and its wrap mode before its size): with none it asks for one word a
line and grows its container off the screen.

### Menus, the shrine and shared UI

- **Title** (`scenes/title/`): the dusk in parallax layers `title.layer.0..3` drifting on slow
  sines (`Title.drift(layer, t)`, never more than its overscan), the logo, Play, Shrine, *How to
  play* and Settings. `HelpOverlay` (`scenes/common/help_overlay.gd`) shows one illustrated card
  per thing to know and opens by itself until the save has `help_seen`.
- **Maps** (`scenes/maps/`): all six maps in a 3-column grid, each with its ground and path as a
  thumbnail, kanji, name, a line about it (`mapinfo.*`), the best stars, and "clear X first" while
  locked. A map opens when the one it names in `unlock_after` has a star or is in `opened`.
- **Shrine** (`scenes/shrine/`): `ShrineView` draws the hall with the upgrades owned; the shop is a
  shelf (`shrine.shelf`) by section (towers, branches, talents as a 3-rank tree, charms, shrine,
  skins), each item large with its art, name, short line, price and owned count. Tapping an item
  opens its info card with *Buy · price*, which asks once more before `Shop.buy`. The rituals:
  omikuji (free once a day, a bad one tied to the rack), ema (a wish), saisen (`offering.saisen`
  through `Shop.buy`). The charms for the next run fill `Loadout.charm_slots()` slots.
- **What the shrine keeps** (`ShrineState`, save key `shrine`): `{charms: [id, …], wish, saisen,
  omikuji: {day, fortune, tied, spent}}`. `Main.play` turns it into the run's `Loadout`
  (`loadout_for(owned, today)`: charms as far as owned and within the slots, the saisen, today's
  untied, unspent fortune, the wish), spends each charm taken along with `Shop.use`
  (`Main.use_charms`; one the server will not spend stays home), then marks the saisen and the
  fortune used (`run_started`).
- **Info card** (`scenes/common/info_card.gd`): `InfoCard.open(parent, kind, id)` for kinds
  `tower`, `branch`, `ability`, `yokai`, `charm`, `talent` and `item` (shrine upgrades, skins, the
  saisen); `open_with_action(…, text, confirm)` adds a button that emits `action_pressed` after the
  confirm tap. `InfoCard.facts(kind, id, rules)` says what the card shows without drawing: name and
  role keys (`card.<kind>.<id>.name|role` in `i18n/meta.csv`, a charm's id without `charm.`), the
  art id, numbers read from content (cost, health, damage, rate, range, damage type icon
  `ui.damage.<type>`, ability cooldown, cost growth; a yokai's health by level, speed, shields,
  lives and what it resists from `resist`, or `area_resist`; a charm's place and effect; a talent's
  effect per rank), and the tasks it asks (DESIGN.md "Actions and their tasks").
  `InfoCard.catalogue_card(item_id)` maps a shop item to its card. Every id in content and the
  catalogue has a card text in English and Czech (`test_info_card.gd`).
- **Results** also list the new words the run met, with reading and meaning, from `Session.hint`
  for each session item of standing `new`, asked before `Session.finish()`. Screens that wait on the server keep the
player from racing it: results enables **Again** and **Maps** only once `Session.finish()` has
replied, and the connect screen calls `Connect.cancel()` on **Back** and ignores a reply of
`{"status": "cancelled"}` (whoever cancelled decides what happens next).

### Layout

The logical screen is 1920×1080 with `canvas_items` / `expand`: on a wider screen the viewport
grows wider (2400×1080 on a 20:9 phone), on 4:3 taller (1920×1440). Nothing in the battle assumes
1920: `QuestionPanel.layout(size)`, `BattleHud.layout(size)` and `Battle.board_fit(size)` place
everything from the viewport size, and run again on the viewport's `size_changed`.

| Layer (CanvasLayer) | What | Where |
| --- | --- | --- |
| world (no layer) | `Board` (ground, paths, a flying route drawn as dashes in the air, ice, stalls, walls, swaying plants, pads, yokai, night lights and fog), `BattleEffects` and `BoardWeather` (snow, blizzard veil, fireworks, rain), under one `Node2D` | scaled by `board_fit`: at most 0.9, centred below the HUD's 100 px strip; ground and paths bleed 720 px past the map so wide or tall screens show no void. While a question is open it slides up (`Battle.pan_for`) so its target stays 70 px above the sheet, and back when the sheet closes |
| 1 | the washi overlay (day maps) | full screen |
| 4 | `BattleHud`: spirit and lives, Leave, the wave with its focus pips, the combo meter, banner, toasts, tips, one-time notes; `WaveStrip` (the coming wave in Prepare, foldable); Start wave / Call next wave; the kitsune-men reroll; the equipped charms | plates along the top edge, the combo plate at the right edge; the strip along the bottom edge (no map has a path there, a test checks it; a long wave's cards shrink to stay clear of the corner buttons), the wave button in the bottom-right corner, the reroll bottom-left, the charms down the left margin outside the board |
| 5 | `ActionMenu`: the radial build menu (each slot's caption on its outer side: damage-type icon, name, short role `role.tower.<id>`), upgrade and branch cards (role in up to two lines, shrunk to fit, `UiTheme.fit_label`), the repair card, each with an *i* button | around the tapped pad, kept on screen; a tower's cards open above it, or below it when above would cover the HUD strip |
| 7 | `QuestionPanel`: the bottom sheet | full width, 40 % of the height; prompt column 36 %, answers in a 2×2 grid |
| 9 | the flying answers, the spirit flying home and the ability flash | full screen |
| 11 | info cards (`InfoCard.open(parent, kind, id)`, the shared card of `scenes/common/`) | centred |

### Actions, tasks and the run

`scenes/battle/battle_actions.gd` is the only place a tap becomes a question and an answer a
command; it holds no state of its own beyond the menu's offered tasks.

1. **Tap.** A yokai → `&"break"` (`Tasks` turns a boss into `&"boss"`); a charged tower's badge →
   `&"cast"`; in Prepare an empty pad or ruins → the build menu and a tower → its upgrade card
   (and a repair card when damaged). In a wave a pad or an uncharged tower shows a lock and
   "Between waves" instead, and a charged tower's card offers only its ability. Taps act on
   release; a press held 0.45 s is a **long press** and opens the info card of the yokai or
   tower under it. A preview card or a charm icon opens its info card on a tap.
2. **Menu opens.** `BattleActions.offer(action, context, run.asked)` picks the task once per
   kind of question (any build; an upgrade by the tier it leads to) and the battle prefetches its
   question. Picking then asks exactly that task, and reopening a menu offers the same one while
   its question waits in the Session's cache, so opening a menu never spends a question. Casts
   and breaks are asked on the tap.
3. **No word to spare.** `offer()` / `ask()` return no task for a build, upgrade or cast: the
   menu shows the doubled price (`run.build_cost(…, true)`, `run.upgrade_cost(…, true)`, checked
   with `run.can(…, true)`) with a note, and the pick is done at once with
   `without_question = true` (a cast at ×1). A break with no question left is refused
   (`no_word`).
4. **Ask.** `BattleActions.ask()` → `{action, context, task, without_question}` or
   `{refused: reason}`; the panel opens with it. Build, upgrade and repair are refused with
   `not_prepare` in a wave. A break or boss question spends a focus charge when it is asked
   (`run.spend_focus()`); with none left it is refused with `no_focus`, the pips shake and a
   toast gives `run.focus_ready_in()`. Every question the Session sends is counted in
   the run: `Session.question_requested(item)` → `run.asked_about(item)` (a prefetched question
   once, when it is sent).
5. **Answer.** `settle(req, right)`: `run.answered(right)`; when right, `run.charge(id, amount)`
   for each entry of `Tasks.charges(task)`; when wrong, `run.cooldown(…)` for build, upgrade and
   repair, or `run.mark_missed(item)` and `run.break_failed(uid)` for a break. A right answer
   flies to its target and `apply(req)` runs the command when it lands (`build`, `upgrade`,
   `repair`, `break_shield`, `cast`); a reason it could not any more (the yokai is gone) becomes
   a toast.
6. **Draw.** The battle draws from `run` state and the step's events only; pads read
   `run.cooldown_left()` (asked only while `run.has_cooldowns()`), `shield_spent` fades a layer
   with a note, `wave_prepare` cards show each yokai's `layers` and `count`. What the new events
   show:
   - `healed_full`: the yokai flashes green, its bar refills, "Healed!" over it.
   - `spirit` after `shield_broken` (or a kill, or `wave_called`): "+N 霊" pops up where it was
     won and flies into the counter, which swells when it lands.
   - `tower_threat`: a warning with a countdown ring on the tower and a ring round its pad, and a
     toast naming it; `tower_hit` flashes the tower red (a rokurokubi's neck reaches out to it);
     `tower_destroyed` toasts the loss, and the ruins say "Rebuild in Prepare".
   - `hit` with `resisted` >= 0.5 (the smallest resistance in content; a test checks every one
     shows): a grey puff, the icon of the hit's `resisted_by` and "resisted"; a `phased` hit (a
     shot through a yūrei) a pale puff and "passes through", with no damage-type icon.
   - `threat_cancelled`: the warning goes and "Blow stopped!" shows over the tower.
   - `fireworks`: `particles.fireworks` and drawn shells burst in a band along the top edge
     (`BoardWeather.SKY_BAND`), on the weather's `sky()` layer, which `Board.put_under_entities`
     puts under the towers and yokai; shells keep their colour at half strength, the particles'
     sparks fly a third as far and their white glow is left out, and a burst lightens the night
     tint at most halfway (`GLOW_LIGHTEN`); `blizzard`: a white
     veil, driving snow, a toast, and every tower's range circle with the lost band shaded.
   - `revived`: a banner and a flash at the shrine; `wave_called`, `wave_rerolled`: toasts.
   - A nopperabō wears a **New word** label over its word; the first one in a save also shows a
     note (save setting `seen_new_word`), placed by `BattleHud.note_rect` at the top or low on the
     board above the toasts and where the question sheet comes up, whichever is farther from the nopperabō. Labels over a yokai stay below the HUD
     strip (`Battle.label_floor()`, set on each view every frame), and "Healed!" rises beside the
     body when the head carries labels (`Battle.healed_at`).
   - A pad's "Between waves" lock note clears as soon as another action is asked.
   - Towers show the ability's cooldown ring (`Tower.cooldown_left`), their range while their
     card is open, and their attack loop (`tower.<id>.<tier>.attack`) on a shot. Karakasa hop, a nurikabe shows the wall it makes, a jorōgumo's spiderlings come out on
     a thread.
   - Shield rings sit at `Assets.shield_center(walk) - Assets.anchor(walk)` (mirrored with the
     sprite) and are scaled by `Assets.shield_radius(walk) / Assets.shield_radius(&"yokai.shield")`
     times the yokai's drawing scale (`YokaiView.shield_spec`).

### Time

`Battle._process` adds `delta × panel.time_scale(calm) × speed` to an accumulator and calls
`run.step()` per `Run.STEP` (at most 6 a frame). The panel's scale is 1 while it is closed and
`GameSettings.question_scale()` (0.4, or 0.2 with *Calm*) from the tap until it closes, loading
included. Prepare has no clock: the sim keeps stepping (cooldowns, the combo window) until
Start wave. A shield break freezes the sim for 40 ms (hit-stop). The panel's own timers (right
0.6 s, wrong 1.2 s) and every effect run in real time, so feedback never slows down with the
battle. Yokai are drawn between the last two steps (`PositionTrack`), so a slowed battle still
moves smoothly.

### Offline mode

In a debug build only (`OfflineMode.requested`), `-- --offline` (or the save setting `dev_offline`) installs
`scenes/dev/offline_transport.gd` under `Api`: a pretend server with `sample_words.json` (about
270 N5–N4 words; families computed as the real server does: one id per distinct kanji, in order),
sessions dealt by the queue rule, distractors from the whole sample (same kind and similar length
first, drawn at random from the closest, never the same option text twice), local grading, hints,
a payout under a fake cap and a fake shop selling `shop_catalogue.json`, a copy of
`data/game-catalogs/yashiro.json` that a test keeps equal to it. Everything above `Api` runs unchanged; the save
goes to `user://save_offline.json`. `scenes/dev/battle_demo.tscn` lets a bot play through the real
UI for Movie Maker (`map=` any map id, `speed=`, `accuracy=`, `seed=`, `shots=`, `log`, `quit`
once the key moments are saved). Its bot builds and upgrades in Prepare and then presses Start
wave, breaks shields only while it has focus, and calls the next wave when the board is nearly
clear. A window size other than the project's is set with an `override.cfg` (Movie Maker keeps
the project's window size and ignores `--resolution`).

## Tests

- `tests/sim/`: every rule in DESIGN.md that matters has a test (shields cut damage 75 %, kanji link
  cracks families, missed words return with +1 layer, combo steps, stars, tower ruins and the
  yakuyoke charm, Prepare-only building, focus, cooldowns, rising costs, threats, damage types, the
  new yokai, maps and charms). Balance (`test_balance.gd`, all six maps): a perfect bot wins every
  map (3 stars on maps 1–2, 2+ elsewhere) yet leaves pads empty or below tier 3; a typical one
  (80 % right, 2 s late) wins maps 1–3 four times in five and maps 4–6 three; one that never answers
  loses by wave 4; runs average 6–9 minutes.
- `tests/input/`: every case in `data/romaji-fixtures.json`.
- `tests/api/`: request building and error mapping, against a fake transport (no network).
- `tests/game/`: `Tasks.for_action` follows the table; content files load and refer to real ids.
- `tests/scenes/`: what the scenes decide without drawing: taps → tasks → commands (including the
  menu's offered task and actions without a question), the question panel's states, keys and
  layout at 1920×1080, 2400×1080 and 4:3, the HUD's and board's layout, pads and yokai views
  (art rebuilt only on change, shield rings, hurt and death frames), results waiting for the
  payout, the offline server, and every string in English and Czech.
