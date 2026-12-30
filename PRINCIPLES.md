# Principles

Things we want to **keep true** as Kantanji grows. When a feature, design, or data change
conflicts with one of these, either change the feature or change the principle here on purpose,
never by accident.

Future work lives in [ROADMAP.md](ROADMAP.md). This file is about *how* we build, not *what's next*.

## How to read / edit

Each principle has:

- **Rule** — the one-line commitment.
- **Why** — the reason, so edge cases can be judged.
- **In practice** — what it means for features and data.
- **Today** — where it already holds and where it doesn't yet (`holds` / `partial` / `not yet`).

Status of the principle itself: `core` (agreed) or `candidate` (proposed, needs a decision).
To add one, copy a block and keep it short.

---

## 1. Learning follows an order `core`

**Rule:** Every learner has an active learning order (a sequence of kanji, split into sets), and
their progress is a position in that order.

**Why:** "What do you already know?" is the question every other feature depends on. Without an
order, we cannot tell a word the learner can read from one they can't.

**In practice:**
- Each order is a dataset: Japanese school system, Kanji Book (BKB / MUNI courses), Genki, or a
  custom one.
- The learner's known kanji = everything before their current set in their order (plus anything
  marked as known).
- An order must be complete from the beginning. A set that starts at kanji 81 still needs 1–80
  defined, or the vocabulary will be sorted wrong. (KanTanJi solves this with
  placeholder `setto-` sets.)

**Today:** `partial` — KanTanJi orders data by sets. A learner chooses an order once, with the kanji they
start from: those before it count as known. New words come only from the decks of it they are learning, and
the next one is offered when those are known. In a class it is the class's order, at its current unit, for as
long as the class is entered; the learner's own order comes back when they leave it, and what they know
carries over, as items are the same in every course. Every course also has a guided class anyone can join,
which goes at the learner's own pace from the unit they choose to start at. The reader and the word filters do
not use it yet.

## 2. Show only what the learner can read `core`

**Rule:** Where it makes sense, show words containing only kanji the learner already knows. Kanji they
haven't learned yet appear with furigana, or as kana only.

**Why:** Active learning works when the learner can actually read what's on screen. A word full of
unknown kanji is noise, not practice.

**In practice:** vocabulary falls into three tiers (same as KanTanJi's automated `tango` importance and
Anki tags):

| Tier | Meaning | Default |
| ---- | ------- | ------- |
| **Learn now** (`KanTanJi_Learn_Now`) | only kanji already learned | shown |
| **This set** (`KanTanJi_Learn_Deck`) | contains kanji from the current set | shown, after the kanji is reached |
| **Future** (`KanTanJi_Learn_Future`) | contains kanji not learned yet | hidden, or shown with furigana / kana only |

- The learner can turn this filter on or off. It's a default, not a lock.
- Same rule applies everywhere words appear: exercises, reader, example sentences, games.
- Unknown kanji inside an otherwise readable word or sentence get furigana. Don't drop the whole item.

**Today:** `partial` — KanTanJi computes the tiers and splits Anki packs into base + advanced. The
learner can choose how words are written: always in kanji (the default), in the kanji they know (up
to where they study, and any met in practice) with kana for the rest, or in kana only. Where a kanji
is itself what is asked, it is shown as written. Filtering words by the tiers is not tied to it yet.

## 3. Furigana is a tool for self-testing, not something to lean on `core`

**Rule:** For kanji the learner should know, furigana is hidden until asked for. For kanji they
shouldn't know yet, it's shown.

**Why:** Always-visible readings stop the learner from recalling them.

**In practice:**
- Tap / click to reveal (reader, Anki cards). Revealing must not move the layout.
- A global "show furigana" toggle, remembered per learner (HTML pages already do this).
- Per-character furigana where the reading splits cleanly (`外＜がい＞人＜じん＞`), group furigana
  for words that don't split (`＜大人＞＜おとな＞`).

**Today:** `holds` in reader, Anki, and HTML pages; not yet tied to learner progress.

## 4. Hidden is not deleted `core`

**Rule:** Less important or out-of-scope content is marked down in importance, never removed.

**Why:** Content is expensive to write (thousands of words and sentences entered by hand).
What's too much for one learner or one course is right for another.

**In practice:**
- Importance marks (`tango-`, `tango--`, `kanji-`, `setto-`) lower priority or exclude items from
  output while keeping them and their references in the data.
- Automated importance (tiers above) adds to manual marks; it doesn't replace them.
- Prefer filters and toggles over separate, trimmed copies of the data.

**Today:** `holds` in KanTanJi data; the app imports the result.

## 5. One source of content, many outputs `core`

**Rule:** Content is written once and every output is derived from it.

**Why:** Copies drift. A typo fixed in one place must be fixed everywhere.

**In practice:**
- KanTanJi data (sheets) is the source; PDF, Anki, HTML, JSON, the wallpaper, and the app's
  library are all generated from it.
- Inside the app, custom decks store references, not copies.
- Live database edits made in the app are kept. Fixes from the sheets are added on top of them, not
  overwritten.

**Today:** `holds` for generation and custom decks.

## 6. Recognition first, then recall `candidate`

**Rule:** Each skill is practised with hints first, then without.

**Why:** Easier steps first build confidence and memory; recall without hints is the real test.

**In practice:** stroke order is traced with an outline first, then drawn without one (Anki
writing cards, *Draw kanji*). Word → meaning (multiple choice) comes before word → reading (typed). Every
exercise declares the skill it trains (`meaning`, `reading`, `recall`, `writing`), and every answer
is stored with it.

**Today:** `partial` — flash cards ask for a word only once its meaning holds for a week, and *Draw kanji*
puts the outline away once writing does. The other exercises are still picked freely.

## 7. Complete information in the learner's language `candidate`

**Rule:** Meanings, notes, and explanations are available in full in the learner's language
(Czech first, English too), not just as a gloss.

**Why:** KanTanJi was started to give Czech learners full kanji information in Czech.

**In practice:** UI strings are typed so missing translations fail the build. Content (meanings,
notes, radical names) is localised per language, not machine-translated on the fly. A course word
without a meaning in the chosen language is left out rather than shown in another one, and the course
says how complete it is.

**Today:** `holds` for UI (EN/CS) and radicals; content is mostly Czech.

## 8. Reward showing up, not being right `candidate`

**Rule:** Motivation features reward regular practice, not scores.

**Why:** Consistency matters more than any single result; punishing mistakes discourages practice.

**In practice:** the garden reacts to finished sessions regardless of score; recovery is gradual.
Retakes can only improve standing (best attempt counts). Flash cards pay the same for every rating, so
an honest *Not yet* costs nothing.

**Today:** `holds` (garden, homework, tests, flash cards, card sets, the wanted card, karuta: a round
pays for being finished, wrong cards cost nothing).

## 9. The schedule is never a debt `core`

**Rule:** Spaced repetition decides what is most useful now. It never tells the learner, or their
teacher, that they are behind.

**Why:** A pile of overdue cards is what makes people give up spaced repetition. After a break the
learner needs an easy way back, not a bill.

**In practice:**
- A set ends. It is small unless the learner chooses another size, and as big after two months away
  as after a day.
- No count of waiting cards anywhere: page, badge, notification, teacher's view or API. No "due" or
  "overdue" in the texts.
- The chart of what is known counts what is known, never what waits, and time off takes nothing off
  it. A teacher does not see it.
- What is best remembered comes first, so the first set back goes well. New cards wait until there is
  room.
- *Not yet* brings a card back another day, not again in the same set.
- Stopping at any card keeps what was done. More is offered, never asked for.

**Today:** `holds` (Today, the other small sets, drawing, the chart of what is known).

---

## Open questions

<!-- Things that might become principles. Add a line, discuss, then promote or delete. -->

- Can a learner follow more than one order at once (e.g. class order + personal order)? For now one at a
  time: an entered class's order replaces the learner's own until they leave it.
- Should example sentences follow principle 2 strictly (only known kanji) or always use furigana?
