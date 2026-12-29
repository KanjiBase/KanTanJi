# Yashiro — game design

A tower defence that runs on KanTanJi's external game API (`docs/ext-api.md`). This is the brief for building it; change it when the game changes.

**Yashiro (社)**: yokai march on your shrine along a mountain path. Each yokai carries one of *your* words. Working title.

## Pillars
1. **An answer is power, never a toll.** Every question gives something you want right now: a tower, an upgrade, a broken shield, a charged ability. Nothing is locked behind "answer to continue".
2. **The game never stops.** The question panel slides up while the battle goes on, at 40 % speed (or 20 % with the "Calm" setting). Fast answers mean less time lost.
3. **Every action has its own task.** Building, upgrading, breaking and casting each ask a different skill and form, so a run trains reading, meaning and recall.
4. **Your words are the enemies.** A word's data decides the yokai, and words you miss come back stronger.
5. **Short runs, long goals.** A run takes about 7 minutes; towers, branches and talents open over weeks.

## Run structure
- 8 waves on one map. Each wave starts with a 10 s **Prepare** phase: no enemies, the wave's yokai shown as cards on the path, time to build and upgrade.
- The run's game session has 24–30 items, using the ext API's queue rule (about 60 % faded, 30 % known, 10 % new).
- **Spirit (霊)** is the in-run currency: it comes from broken shields, kills and the combo, and pays for building and upgrading. It resets after the run.
- **Focus combo:** right answers within 15 s of each other raise the multiplier ×1 → ×1.5 → ×2 → ×3, which affects spirit and ability charge. A wrong answer resets it, and that is the only cost.
- The shrine has 10 lives. Stars: 1 for clearing, 2 for ≥ 6 lives left, 3 for 10. Losing still pays bamboo for the answers, because the server's payout is unchanged.

## Actions and their tasks
All tasks are graded by the server, and every choice has 4 options (full credit under the evidence rule).

| Action | Task (skill / form) | Which word | If right | If wrong |
|---|---|---|---|---|
| **Tap a yokai** to break its shield | meaning, choice (`tango_to_imi`) | that yokai's word | shield shatters, spirit, kanji link | answer shown, shield stays, word marked to return |
| **Build** a tower on a pad | recall, choice (`imi_to_tango`): given the meaning, pick the word | a word from the next wave ("scouting") | tower placed, spirit paid | no spirit spent, the pad cools down 3 s |
| **Upgrade** to tier 2 | reading, choice (`tango_to_reading_choice`) | a next-wave word | tier 2 | the same, with a cooldown |
| **Upgrade** to tier 3 / branch | reading, typed (`tango_to_reading`), romaji turned to kana in the game | the weakest word in the session | the branch is chosen | the same, with a cooldown |
| **Cast** a charged ability | the tower's own task: archer reading choice, onmyōji meaning choice, monk typed recall (`imi_to_reading`), miko recall choice | the leading yokai's word | the ability fires, ×combo | the charge is kept, try again |
| **Boss shield** (oni) | two stages: reading choice, then meaning choice | the boss's word | each stage breaks one layer | the layer stays |

- **Shields don't make enemies immune:** they cut 75 % of tower damage. Towers can grind shielded yokai down, but from wave 4 on you cannot hold without breaking shields. So answering is the strongest move, never a gate.
- **Kanji link:** breaking 電車 cracks the shield (−50 %) of every yokai on screen whose word shares a kanji (電話, 電気). A glowing thread and the shared kanji flash between them. This rewards noticing word families.
- **The answer becomes the shot:** on a right answer, a projectile flies from the chosen option to the target or tower. It is the main moment of feedback.
- **Question budget:** the server takes at most 6 questions about one word in a session. Each word keeps enough of them for the shields it still has to lose (every layer on the board, in the coming wave and in later waves, plus one for a likely miss). Build, upgrade and cast questions use only words with questions to spare. When no word has any, the action is done without a question: building and upgrading cost **double spirit**, a cast fires without the combo multiplier. A yokai never carries more layers than its word has questions left: a layer that can no longer be asked for is spent (it fades without spirit). So answering stays the strongest way through, and running out of questions never stops the game.
- One question is open at a time. Tapping another yokai while one is open queues nothing, so the player's focus stays clear.

## Towers (powers drawn from Japanese myth)
Archer and onmyōji are free. Monk and miko are bought in the shop. Maps have 8–10 build pads. Towers have health: some yokai attack them (see Yokai). A destroyed tower leaves ruins. Rebuilding asks the Build task again at half the spirit, and keeps tier 1 only.

| Tower | Role | Tier 3 branch A | Tier 3 branch B | Ability (charged by its task) |
|---|---|---|---|---|
| **Archer 弓**, under Hachiman, god of archers | fast, single target | **Tametomo's bow** (the legendary archer): long range, pierces cracked shields, ×2 vs bosses | **Hamaya 破魔矢** (the demon-breaking New Year arrow): 3 targets, extra damage to shields already cracked | **Kaburaya 鏑矢**: a whistling arrow whose sound drives every yokai on screen back along the path for 1.5 s |
| **Onmyōji 陰陽師**, after Abe no Seimei | area talismans | **Raijin's drums**: chain lightning that jumps along kanji links | **Yuki-onna's breath** (a tamed snow spirit): area slow and frost | **Seiman seal 晴明紋**: a five-point star binds every yokai inside it for 3 s |
| **Monk 僧**, after Fudō Myōō | heavy hits, stun | **Bonshō 梵鐘** (temple bell): area stun every 6 s | **Niō 仁王** (gate guardian): huge hit that ignores shields | **Fudō's rope 羂索**: the leading 5 yokai are tied in place for 2 s |
| **Miko 巫女**, for Amaterasu | support aura | **Ōnusa 大幣** (purification wand): reveals hidden yokai, bonus against spirits | **Kagura suzu 神楽鈴** (dance bells): +ability charge for towers in range, heals 1 life per wave | **Ama-no-Iwato 天岩戸**: the sun comes out of the cave, a flash that stuns all and doubles damage for 3 s |

Later towers listed in ROADMAP: Susanoo (a storm blade), a kitsune ally (a fox spirit that copies the nearest tower).

## The shrine: charms and offerings
Between runs you visit your shrine. Items never answer for you: none breaks a shield, places a tower or upgrades one. They protect and boost.

**Bought with bamboo, used up** (2 charm slots a run, +1 with the *Shrine keeper* talent):

| Item | Where | Effect |
|---|---|---|
| **Omamori お守り, 厄除け yakuyoke** (ward off misfortune) | hung on a tower | the tower survives one destruction: the charm burns up instead |
| **Omamori 必勝 hisshō** (certain victory) | tower | +20 % damage for the run |
| **Omamori 学業 gakugyō** (study) | the shrine | the focus combo lasts 25 s instead of 15 |
| **Ofuda お札** (paper talisman, 3 uses) | tap a yokai | seals it in place for 4 s; the shield stays |
| **Shimenawa 注連縄** (sacred rope) | across the path | yokai crossing it slow by 30 % for the run |
| **Morijio 盛り塩** (salt piles) | by a pad | spirits (hitodama, illusions) in range take double damage |
| **Omiki お神酒** (offering sake) | the shrine | restores 3 lives once, when you drop below 4 |

**Free rituals:**
- **Omikuji おみくじ** (fortune slip), once a day: a run modifier from 大吉 *daikichi* (+50 % spirit) down to 凶 *kyō* (yokai +10 % speed). As at a real shrine, you can tie a bad fortune to the rack to cancel it.
- **Ema 絵馬** (wish plaque), each run: pick a wish ("break 15 shields", "no tower lost", "cast 5 abilities"). If it comes true, the run gives a bonus star toward map unlocks and a small spirit gift next run.
- **Saisen 賽銭** (coin offering): drop 10 bamboo into the box at the start of a run for +15 starting spirit. A small, optional bamboo sink.

Balance numbers live in data files (`content/towers.json`, `content/enemies.json`, `content/waves/*.json`), not in code.

## Yokai (from word data)
| Word data | Yokai | Trait |
|---|---|---|
| noun | **Kappa** | heavy shield, slow |
| verb | **Tengu** | fast, cuts corners on flying maps |
| adjective | **Kitsune** | −50 % area damage; when hit leaves an illusion that has no shield |
| known word | **Hitodama** (will-o'-wisps) | come in swarms of 3–5, no shield, low health |
| new word | **Nopperabō** | slow, shows the word's reading and meaning over its head (it is teaching) |
| faded (due) | any, **glowing gold** | +100 % spirit when its shield is broken |
| often missed / wave 4 and 8 | **Oni** boss | two-layer shield; its club smashes the nearest tower (heavy tower damage) |
| late-wave elite (any word) | **Kamaitachi 鎌鼬** (sickle weasels of the wind) | dart past towers and slash them as they go |
| map 3 boss | **Tsuchigumo 土蜘蛛** (earth spider) | webs towers, so they fire at half speed until its shield is broken |

A word's level sets health. A word missed in this run returns next wave with +1 shield layer and leads the wave. Late waves add modifiers: *warded* (the shield regrows unless broken), *swift*, *splitting*.

## Maps (opened by play, stars saved)
1. **Bamboo Grove 竹林**: one winding path, 8 pads, day. Waves 1–2 are the tutorial.
2. **Mountain Pass 山道**: two paths merge, night fog (the Purifier shines), lantern lights.
3. **Castle Town 城下町**: a long path over bridges; tengu cut across.

Map 2 opens after clearing map 1, and map 3 after map 2. Endless mode and a hard mode are listed in ROADMAP for later.

## The shop (bamboo, permanent, server catalogue)
- **Towers:** monk 400, miko 600.
- **Branches:** one tier-3 branch per tower is free; the second costs 250.
- **Talents** (3 ranks each, 100/200/300):
  - *Deep well* (+10 starting spirit a rank)
  - *Sacred ground* (+1 life)
  - *Quick mind* (+10 % ability charge)
  - *Kanji resonance* (kanji link −50 % → −65 → −80 → −100 %)
  - *Long dawn* (+3 s Prepare)
  - *Shrine keeper* (1 rank, 300: a third charm slot)
- **Charms and offerings** (used up, see "The shrine"): omamori 40–60, ofuda 30, shimenawa 50, morijio 40, omiki 60. Kept cheap so they feel like a treat.
- **Shrine upgrades** (cosmetic, permanent): torii, lanterns, komainu (lion-dog guardians), a sakura tree, shown on the shrine screen and in battle at the end of the path. 150–400.
- **Cosmetics:** tower skins, 150–400.
- The whole catalogue is about 5 000 bamboo, a few weeks of practice plus play at the 150/day game cap. Prices are checked against the garden's prices before release.
- Bamboo comes from practice and games. Buying never changes how answers count.

## Feel ("juice")
- **Look:** ink-and-paper palette: vermilion torii, indigo night, bamboo green, washi texture overlay. Kenney CC0 tower defence and fantasy sprites, recoloured by a palette-swap shader.
- **Hits:** particle bursts, a 40 ms hit-stop on a shield break, shields shattering into shards with the kanji glyph flying out, light screen shake on boss stomps, damage numbers, an ink-splash shader on death, tower recoil tweens, a flame on the combo meter.
- **Light:** `PointLight2D` lanterns on the night map; abilities light up the board.
- **Sound:** a taiko hit on a right answer, a soft chime on a wrong one, CC0 SFX and a looping track; separate mute toggles.
- **Japanese text:** a CC0/OFL Japanese UI font (Noto Sans JP subset) and a brush font for big kanji. Licences go in `CREDITS.md`.
- **Phone first:** landscape, big tap targets, a bottom-sheet question panel at 40 % height.
- **Onboarding:** tips scripted into map 1, waves 1–2: tap a yokai, build on a pad, upgrade.

## Learning integrity (unchanged rules, from plan F)
- Every question is a `POST /questions` call and every answer a `POST /answers` call.
- The server grades and applies the evidence rule; missed words come back.
- `finish` pays once, through the practice payout and the game cap. The game never sees an answer key before it answers.
