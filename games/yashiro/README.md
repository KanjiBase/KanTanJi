# Yashiro (社)

A tower defence on KanTanJi's external game API: yokai march on your shrine, each one carrying one
of your words, and every answer is power (a tower, an upgrade, a broken shield, an ability). What
the game is: [DESIGN.md](DESIGN.md). How it is built: [ARCHITECTURE.md](ARCHITECTURE.md). The
server contract: [docs/ext-api.md](../../docs/ext-api.md), section "For games".

Godot **4.8**, Compatibility renderer, landscape 1920×1080 logical.

## Run it

`godot` below is the Godot 4.8 binary (`$GODOT_PATH` on the dev machine; use the `_console`
build for headless runs on Windows).

```bash
godot --headless --path games/yashiro --import        # once, and after new assets or strings
godot --path games/yashiro                            # the game (title → connect → maps → battle)
godot --path games/yashiro -- --offline               # the game without a server (see below)
```

Or open `games/yashiro/project.godot` in the editor and press Play. To pass `--offline` from the
editor, put it in *Project → Project Settings → Editor → Run → Main Run Args* behind `--`.

## Play against a local KanTanJi

1. Start KanTanJi with the app: `docker compose --profile app up --build` (web on
   <http://localhost:3000>), or run it without Docker as in the main README. Sign in and have at
   least one deck with words.
2. Start Yashiro, press **Play**. The connect screen asks for the KanTanJi address
   (default `http://localhost:3000`; on a phone use the computer's LAN address, e.g.
   `http://192.168.1.20:3000`) and shows a code such as `KQ7M-X4PD`.
3. In KanTanJi open **Settings → Apps** (or the link the game shows,
   `<server>/?connect=<code>#/settings`), enter the code and approve with your password.
4. The game picks up its token by itself and opens the maps. The token is kept, encrypted, in
   `user://auth.cfg`; *Settings → Sign out* on the title screen forgets it.

Served by KanTanJi itself on the web (`/games/yashiro/`), the game uses the page's sign-in and
skips the code.

Each run starts a game session of up to 30 of your words (the server picks the decks), asks
every question with `POST /questions`, sends every answer to the server for grading, and calls
`finish` on the results screen, which pays bamboo through the practice payout and the daily game
cap.

## Offline / dev mode

In debug builds (the editor, or the `godot` binary on a checkout), `-- --offline` (or the save
setting `dev_offline`) swaps the network for
`scenes/dev/offline_transport.gd`: a pretend KanTanJi that deals a session from
`scenes/dev/sample_words.json` (about 270 JLPT N5–N4 nouns, verbs and adjectives with readings,
romaji and English/Czech meanings, levels 1–5 and a mix of standings including new, faded and
often-missed words; kanji families computed from shared kanji). A session is dealt by the server's
queue rule (60 % due, 30 % known, 10 % new); a choice's distractors come from the whole sample,
prefer the same kind and a similar length, never repeat an option text (速い and 早い share
はやい) and change from question to question. It grades answers locally, gives hints for new words,
pays on finish under a fake daily cap, and runs the shop against a fake bamboo balance from
`scenes/dev/shop_catalogue.json`, a copy of the server's `data/game-catalogs/yashiro.json` (an
export cannot read outside `res://`; a test checks the two sell the same items at the same
prices). After a sample edit, `test_offline_transport.gd` checks that every romaji types its
reading. The real `Api`,
`Session`, `Shop` and `SaveGame` code runs on top of it unchanged; the save goes to
`user://save_offline.json`. An exported release build ignores both switches (`OS.is_debug_build()`
is false there), so a player cannot reach the fake bamboo balance. There is no export preset in
the repo yet; `scenes/dev/offline_*.gd` must stay in an export because `main.gd` and the title
reach `OfflineMode`, but the self-driving dev scenes (`battle_demo`, `screens_demo`,
`art_showcase`, `api_probe`) can be left out of it.

## Controls

- **How to play** on the title shows the basics with pictures (also by itself the first time).
- **Prepare, then Start wave.** Between waves there is no clock: the coming yokai are shown as
  cards along the bottom edge (tap one for its info card, the tab folds the strip away), and you
  build, upgrade and repair until you press **Start wave** (bottom right). During a wave a pad or
  tower only shows a lock and "Between waves".
- **Tap an empty pad** for the build menu, **a tower** for its upgrade card (and a repair card when
  it is damaged). A price marked ▲ has risen: each further tower of a type costs 25 % more.
- **Tap a yokai** to break its shield (boss: two stages). Each answer uses one **focus** charge (集中,
  the pips under the wave number); they come back over time, and with none left the game says
  when the next one comes; closing a question with × costs no charge. A missed break heals the yokai to full; a broken shield pays spirit
  ("+N 霊" flies into the counter).
- A gold badge above a tower means its ability is charged: tap it to cast. After a cast every
  tower of that type cools down (the ring round it).
- Once a whole wave is on the board, **Call next wave** starts the next one at once for bonus
  spirit.
- A red **!** over a tower: a yokai is about to strike it; stun, bind or seal the striker to stop
  the blow. Damaged towers show a health bar; repair them in Prepare.
- **Long press** a yokai or tower (or the *i* on a card) for its info card: what it does, its
  numbers, its damage type or what it resists, and what it asks.
- The kitsune-men charm adds a **Fox mask: new line-up** button in Prepare that swaps the coming
  wave's words for others.
- The question panel slides up while the battle runs on at 40 % (20 % with *Calm*). Answer with a
  tap, the keys **1–4** or **A–D**; typed answers take romaji and turn into kana as you type.
  **Esc** or × closes a question you do not want to answer.

## Test

```bash
godot --headless --path games/yashiro -s addons/gut/gut_cmdln.gd                       # everything
godot --headless --path games/yashiro -s addons/gut/gut_cmdln.gd -gdir=res://tests/scenes
```

`tests/scenes/` covers what the scenes decide without drawing: the question panel's state machine
and keys, which task each tap asks and what a right or wrong answer does, the blending of yokai
between sim steps, the offline transport, the menus' layout on every screen shape, that every
tower, yokai, charm, talent and shop item has an info card in both languages with its numbers from
content, the shrine's loadout and rituals, and that every string exists in English and Czech.

## Look at it

Dev scenes in `scenes/dev/` drive themselves, for Movie Maker frames:

```bash
# a bot plays map 1 offline through the real UI (taps, menus, the question panel, Start wave)
godot --path games/yashiro --write-movie shots/battle.png --fixed-fps 30 --quit-after 1800 \
      res://scenes/dev/battle_demo.tscn -- --offline
# options after --: map=<any of the six> speed=5 accuracy=0.8 seed=3 log quit shots=<dir>
#   shots=<dir> saves one PNG per key moment (prepare, menus, question, shatter, missed break,
#   tower threat, resisted hit, info card, a pad locked in a wave, called wave, fireworks (also with
#   a question open), blizzard, a new word's labels, ability, boss, end, results); quit stops once the main ones are saved
# without a window, to read the log for script errors:
godot --headless --path games/yashiro --fixed-fps 30 --quit-after 9000 \
      res://scenes/dev/battle_demo.tscn -- --offline log map=festival_night

# every screen once (help, title, connect, maps, the shrine's shelf, talents and omikuji, three
# info cards, results), optionally in Czech
godot --path games/yashiro --write-movie shots/m.png --fixed-fps 30 --quit-after 1500 \
      res://scenes/dev/screens_demo.tscn -- --offline shots=<dir> lang=cs
```

`shots/` is git-ignored. `art_showcase.tscn` shows every asset; `api_probe.tscn` pokes a real server.

Movie Maker keeps the project's window size (1280×720) and ignores `--resolution`. To film another
shape, put an `override.cfg` next to `project.godot` for the run (and delete it after), e.g.
`window/size/window_width_override=1600` and `…_height_override=720` under `[display]` for a 20:9
phone (the same layout as 2400×1080), or 960×720 for 4:3.

## Scenes

| Path | What |
| --- | --- |
| `scenes/main.*` | Entry: language, offline switch, the save; swaps one screen at a time. |
| `scenes/title/`, `connect/`, `maps/`, `results/` | The screens, each laid out from the viewport (`layout_rects(size)`, tested at 1920×1080, 2400×1080 and 4:3). The title drifts its dusk layers; the maps show all six with stars and what to clear first; results list the words missed and the new words met. |
| `scenes/shrine/` | The shrine between runs: your shrine with its upgrades (`shrine_view.gd`), the rituals, the charms for the next run, and the shop as a shelf by section with the talents as a small tree. `shrine_state.gd` keeps the setup for the next run in the save. |
| `scenes/common/` | Shared UI: `InfoCard` (what any tower, branch, ability, yokai, charm, talent or item does), `HelpOverlay` (how to play, shown once). |
| `scenes/battle/battle.*` | One run: steps the sim, draws it, turns taps into questions and right answers into commands. |
| `scenes/battle/question_flow.gd`, `question_panel.gd` | The panel's state machine and the bottom sheet that shows it. |
| `scenes/battle/battle_actions.gd` | Tap → task (`game/tasks.gd`) → Run command, and the cost of a wrong answer. |
| `scenes/battle/board.gd`, `pad_view.gd`, `yokai_view.gd`, `effects.gd`, `hud.gd`, `action_menu.gd` | Drawing: the map, towers, yokai, pooled projectiles and particles, the HUD, the build and upgrade menus. |
| `scenes/battle/wave_strip.gd`, `weather.gd` | The coming wave's cards in Prepare; snow, blizzard, fireworks and rain over the board. |
| `scenes/app/` | Settings, the theme, sounds, error sentences. |
| `scenes/dev/` | Offline mode and the self-driving dev scenes. |
| `i18n/*.csv` | UI strings (`keys,en,cs`), one table per area (`strings.csv`, `client.csv` for api/ messages, `meta.csv` for menus, shrine and info cards, …); every table in the folder is loaded, and a key lives in one table only. |

## Strings and translations

The CSVs in `i18n/` are the source. Godot's CSV importer turns each into one
`<table>.<lang>.translation` per language next to it (`strings.en.translation`, …), and
`GameSettings.load_translations()` registers every one it finds in `i18n/` at start. They are git-ignored: `--import`
makes them, and an export runs the importer itself and packs them (checked with Godot 4.8: a
`--export-pack` from a checkout without them stores `res://i18n/*.translation` in the pack, and the
game loads them from there; the CSVs themselves are not packed). So after editing a CSV, run
`--import` (or open the editor) before running the game or the tests.
