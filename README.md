# Kantanji

A Japanese vocabulary trainer with a reader, a deck builder and a garden to grow while you study.

- **Backend** — Python + FastAPI, PostgreSQL via SQLAlchemy 2 (async) and Alembic
- **Frontend** — React Native (Expo SDK 58) running as a web app *and* on iOS/Android from the
  same source
- **Auth** — JSON Web Tokens (HS256), with student / teacher / admin roles
- **Languages** — English and Czech; four colour themes, light and dark
- **Offline-first** — decks download by themselves; practice, homework, the garden and the reader work with no connection and sync later, and the card collection and *My progress* show what the last sync saved (SQLite on a phone; IndexedDB and a service worker in a browser)
- **Deployment** — Docker Compose, ready for localhost

---

## What it does

### Getting around

The top bar holds no page links. Navigation lives in a **hideable sidebar** — docked open on a
desktop window, a drawer with a backdrop on a phone, where a swipe from left to right opens it and
one back closes it — grouped into Learn / Classroom / More so the entries stay
readable. Under *Go to* at the bottom are links out: the original KanTanJi materials and KanjiBase.

The **Practise** page opens on *Today*: what you know and how firmly, and one button for a small set
(see *Flash cards and Today*). Under it are other sets that start in one tap: **Favourites**, *Tricky
ones*, *Learn new* and *Draw kanji*. The chips beside *Start* change how many a set has and the
exercise Today, Favourites or Tricky ones are practised in; each remembers its own, on every device.
Below them are the practices you saved, and everything else is under **Custom practice…** (see there).
Every deck is downloaded to the device by the next sync.

`src/navigation/routes.ts` is the only file that knows the menu: labels live with the menu entries
rather than on the routes, so "is it in the menu" and "what is it called" are one decision instead
of two that can disagree. `quiz`, everything that adds or changes a deck (opened from *Decks*),
the homework and test editors and `login` are simply absent from it, and `reader` is commented out
for now.

### Practice modes

| Exercise | You see | You answer | Scoring |
| -------- | ------- | ---------- | ------- |
| **Pick the meaning** (word → meaning) | 一年生 (with furigana) | pick 1 of 4 meanings | 1 point |
| **Type the reading** (word → reading) | 一年生 (no furigana) | type いちねんせい — for 十分, either じゅっぷん or じゅうぶん | 1 point, or **½ point if you are one character off** |
| **Pick the word** (meaning → word) | “student prvního ročníku, prvák” | pick 1 of 4 words, without furigana until you answer (or switch it on) | 1 point |
| **Type the word** (meaning → word, typed) | “trochu” | type ちょっと — or the kanji spelling, or a word meaning the same; with *Kanji required*, 学生 rather than がくせい | 1 point, or **½ if one character off** |

**The names** say how you answer (*pick* from four, or *type*) and what you give; the line under
each on the Practise page adds the direction, prompt → answer, with an example. Czech: *Vybrat
význam*, *Napsat čtení*, *Vybrat slovo*, *Napsat slovo*. The statistics use the same names; the
homework editor says them in the plural (*Pick the meanings* … *Type the words*; *Vybírat významy*
… *Psát slova*).

**Typed answers tell the two scripts apart.** Hiragana typed for katakana, or the other way round,
is a mistake (*wrong kana* in the statistics): てれび for テレビ scores nothing, and one kana in the
other script is one character off. The answer box turns romaji into hiragana, and romaji typed in
capitals into katakana (`TEREBI` → テレビ), so no Japanese keyboard is needed. A word with an
optional part, **(お)水**, is right both with it and without it (おみず or みず). After *Type the
word*, the word asked for is always shown with its furigana.

**Kanji required.** Under *Type the word* the Practise page has a switch: *Kana is fine* (the
default) or *Kanji required*. With kanji required, a word that has kanji must be typed with them:
学生, not がくせい. A synonym counts only in its kanji spelling, an answer typed without any kanji
scores nothing even when it is one kana off (め for 目), and an answer one kanji off is still worth
½. Words written without kanji (ちょっと, テレビ) are asked and graded exactly as before. The finished
session tells the server (`options.require_kanji` in `practice.finished`), which grades it the same way.
Homework does not offer the switch.

**A word written the same as another entry** of the deck, such as 十分 (じゅっぷん “ten minutes”,
じゅうぶん “enough”), is right read either way in *Type the reading*, where only the word is shown.
The answer is compared with the nearer reading, and the result names the other one with its
meaning. *Pick the meaning* and *Pick the word* never offer the other entry as a wrong option,
since its meaning is right too.

**Words written without kanji** (ちょっと, テレビ) are asked in every exercise except *Type the reading*,
where the answer would be on screen. Their wrong options are written the same way: kana among kana,
katakana among katakana, so the script does not give the answer away. With no furigana to show, such
a word gets no furigana toggle.

The wrong options are **look-alikes**, not random words: words sharing a kanji come first (火曜日
among 月曜日, 水曜日, 日曜日), then words of the same kind (a verb among verbs). A wrong option never
means the same as the answer, so there is always exactly one right one. Sharing one sense counts
as meaning the same ("účel, cíl" / "cíl, záměr"), and notes such as [uči] / [soto] do not tell
meanings apart. The rule lives in `backend/app/exercises/similarity.py` and its port
`frontend/src/offline/similarity.ts`, held together by `data/distractor-fixtures.json`.

After each answer the right one is shown, the last question included: the results only open on
*See results*. On a computer, **Space** does the same as the Next button (except while typing in
the answer box). The answer box already has the cursor when a typed question appears, so a round
goes type, Enter, Space without touching the mouse. A word from KanjiBase then also gets a small **pencil** beside the bamboo, which
opens its record in KanjiBase in a new tab, to look at it or correct it.

Typed answers are aligned against the correct reading, so the exact characters you got wrong are
highlighted — and so are the ones you left out. You can type romaji (`ichinensei`) and it is
transliterated to kana as you go, so no Japanese IME is needed.

### Custom practice

Four steps, with a line on top that sums up the choice. Any step can be opened directly, and *Start
practice* works from each of them once there is something to ask.

1. **Exercises:** one, or several by turns in one session: graded ones, flash cards and drawing. Each
   word is asked once, in the exercise whose skill you know it least in, or in every exercise if you say
   so. Each exercise declares whether it can be mixed (`mixable`).
2. **Decks:** any number of them (a session takes words from the first 20), whole or by lesson. An order is a group of decks. *The
   decks I am learning*, and in a class *What the class is at*, follow you as you go on.
3. **Only some words:** those with certain tags, or only words you can read: whose every kanji the
   course has taught by that point (KanjiBase's importance level 0).
4. **How many:** any number from 1 to 200.

**The last choice is remembered**, for each class and for all your study (see *The class you are
studying for*). *Save this for next time…* keeps one under a name, up to 30, as a tile on the Practise page: start it,
change it, move it up or delete it, on any device. A deck that is gone is left out, and a saved practice
with nothing left to ask says so.

A session with cards and graded exercises is handed in as two: the server keeps what the learner rated
apart from what the app checked. **Stop here** hands in what was answered. The rules are in
`frontend/src/lib/practicePlan.ts`.

### Flash cards and Today

A flash card is turned over and then rated by the learner: **Not yet**, **Almost** or **Got it**.
*Flash cards: meaning* shows a word or a kanji and asks what it means and how it is read; *Flash
cards: recall* shows the meaning. On a computer, Space turns the card and 1, 2 and 3 rate it.

**The schedule** says when an item is worth seeing again. It is
[FSRS-6](https://github.com/open-spaced-repetition/py-fsrs) with its default parameters, per item and
skill, and every answer feeds it: right is *Good*, half a point *Hard*, wrong *Again*, in any
exercise or homework. Tests do not count, as they name no item. It is worked out from `answer_events`
alone, so practice that syncs late lands in its place, and learners start with the history they have.

**There is never a pile** (principle 9 in [PRINCIPLES.md](PRINCIPLES.md)). Today is as many cards as you
like (ten to start with, 200 at most), picked on the device (`frontend/src/lib/today.ts`):
- What is waiting comes first, the best remembered before the rest, with one place kept for the most
  faded. After two months away the set is as big as ever, and no page says how many cards were left out.
- New cards take the free places, at most 3 in 10, in lesson order: in a class out of what it has
  opened, otherwise out of the decks marked *Learning* (see *Decks*). A word waits for its kanji, and *recall* for the
  meaning to hold for a week.
- Nothing comes twice in a day, *Not yet* included. **Stop here**, and leaving the page, keep what was
  rated.
- *Learn new*, *Tricky ones* and *Draw kanji* are other sets, of five cards unless you choose
  otherwise.

**Ratings count for nothing else.** Accuracy, weak kanji, collectible cards and the steps of a class
ignore them, because nobody checked them. For the same reason cards cannot be set as homework or as a
step. Practising with cards does count as activity.

**Draw kanji** asks for a kanji by its meaning and compares each stroke with where it belongs, by
place, direction and shape, leniently. A stroke that is not it goes away; after two tries it is shown,
and *Show me* writes the whole kanji. The faint outline is there until writing that kanji holds for a
week. The comparison only helps along: the learner rates the card. The strokes are KanjiBase's
reference data (hanzi-writer-data-ja, Arphic Public License; the licence is under *Settings*). A
sync downloads those of every kanji of the decks being learned, and of the next 60 to draw from
other decks (`drawableKanji`, `drawSet`).

**Any exercise.** Today, Tricky ones, Favourites and *Practise these* can be asked as flash cards or in
any exercise the app grades. The set is picked by the same rules, for the skill that exercise trains;
a kanji the exercise cannot ask is asked through one of its words. Today is done after a set of cards,
or in a graded exercise after five answers.

**What you know** is a chart of five steps, by how many days a memory lasts: under 2, 7, 21, 90, and
more. It counts each word and kanji of what you study once, where you know it best. It does not shrink
while you are away, and it says nothing about what waits (`frontend/src/lib/memory.ts`).

### Favourites

A star puts a word or kanji among your **Favourites**: on a flash card once it is turned over, beside
an answer, and in My progress. They are practised from the Practise page, ten at a time or as many
as you choose, the least known first; *See the list* finds one or takes its star off. A kanji or a
KanjiBase word is starred in every deck that has it, and the star is kept when no deck does; a word
from a file is starred in its own deck.

Each star is an operation of its own in the sync, the newest change of an item winning, so stars given
on two offline devices are both kept (`favourite_items`). A guest's stay on the device.

### The class you are studying for

A class is **entered** on the Classes page, with *Enter* on its card. From then on the Classes page
opens on it, and Practise and My progress follow it and say so at the top, until you leave it with
the back arrow beside its name or *Exit class*.

- **Never entered:** all your study, even with a single class. Joining or creating a class enters it.
- **Custom practice** then lists only that class's decks, the ones of its current unit first, and opens on
  that unit's lessons or kanji (see *A class's curriculum*). Your own pick of lessons is kept until the class
  moves on.
- **My progress** counts every unit opened so far: all its decks, and only those lessons and kanji.
- **Your own decks can be listed under a class** (*My decks here* on its page), for you alone: neither
  the teacher nor classmates are told, and they are no part of the curriculum. They then come last in
  custom practice and My progress, and what you know in them comes back in today's cards. New cards
  still come only from what the class studies.
- **Choices are kept for each class and for all your study**, and follow the account to its other
  devices with the next sync; the newest change wins. A guest's stay on the device. The rules are in
  `src/lib/focus.ts`, the storage in `src/offline/preferences.ts`.

### Reader

**Hidden for now:** the Reader has no menu entry and no card on the home page (both are commented
out); `#/reader` still opens it.

Paste any Japanese text. It is scanned against the vocabulary in your library, always taking the
longest match, so 一年生 is read いちねんせい rather than 一 + 年 + 生. **Furigana is hidden until
you tap a word**, which makes the page a self-test rather than a crutch — and the line above each
word is reserved either way, so revealing a reading never reflows the paragraph.

Words the library does not know fall back to per-character readings from the kanji table; kanji it
has never seen are greyed out. A summary lists every kanji in the text with its on/kun readings and
how often it occurs.

### Classes and homework

Accounts have one of three roles.

| Role | Can |
| ---- | --- |
| `student` | Join classes with a code, practise, hand in homework |
| `teacher` | All of the above, plus run classes, share decks, write tests, set homework |
| `admin` | All of the above, plus publish decks to the shared library |

Students and teachers sign themselves up; **admin is granted out of band** with
`python -m app.cli set-role <username> admin` — the register endpoint rejects it.

A **teacher** creates a class and hands out its six-character join code (no O/0 or I/1, because it
gets read off a whiteboard). They can share their own decks — imported or built — with the class (one deck with as many of
their classes as they like), and set **homework** and **tests**.

Both are made of **parts**, the same steps a class's unit holds:

| Part | In homework | In a test |
| --- | --- | --- |
| Exercise | Played on the device, in a language the teacher allows; passed at the pass mark | Drawn as questions when the teacher adds it, so everybody gets the same paper; each can then be changed or removed |
| Custom questions | Multiple choice or typed, each worth as many points as the teacher likes, with their own limit of attempts and rule for showing answers | The same, under the test's limit and rule |
| Reading, handout, note or link | Counts only where the teacher asks students to mark it as done | Shown above the questions that follow it |
| Test | Passed at the homework's pass mark | – |

Homework has a deadline and a pass mark. It is passed when every part is, or when the average is enough,
and its parts are done in any order or **one after another**: a locked part shows a student only its title.
Every attempt is stored and a student's standing is their **best** one, so retaking can only help. Lateness is
stamped at submission time rather than derived later, so moving a deadline afterwards does not
retroactively change who was late.

**The Classes page** lists your classes until you enter one, and then holds everything to do with it on
tabs: **Plan** (its curriculum), **Work** (homework and tests in one place, with a filter), **Handouts** and
**Settings**, plus **Students** (with the join code) and **Progress** for its teacher. Settings has the
name, ordering, language and join code, and copying, archiving or deleting the class; for a student, what the
teacher can see and leaving the class. With no class entered, the work of every class is under the
list, with a teacher's test templates. Old links to the homework, tests and class pages open it.

**A teacher can join a colleague's class** with its code, and is a student there: they do its homework
and tests, see only their own results, and cannot change it. Who may do what follows from the class,
not from the account's role. Who else is in a class is told to its teacher only; its students see how
many they are.

#### A class's curriculum

**Creating a class** starts from an **ordering**: a course or a deck of the teacher's own, whose order of
kanji the class follows, and which part of it (from – to, by number or by the kanji itself). With a pace
(lessons or kanji to a unit), weekdays, a first date and the exercises every unit gets, that makes the
whole plan, shown before anything is saved. A class can also be copied from another or start empty, and
the ordering can be changed in its settings. The class keeps the kanji themselves, not their numbers,
which shift when a course is updated.

A class goes through **units**, in the order its teacher gives them. A unit is about some kanji and
holds **steps**:

| Step | What it is | Done when |
| --- | --- | --- |
| Exercise | Words of a course or deck, by kanji, by lesson or picked by hand, with one exercise or any | Every word was answered right once (in that exercise, if one is set) |
| Homework | See above | Passed |
| Test | See above | Handed in |
| Reading | A Japanese passage, opened in the reader with furigana and meanings to tap | The student marks it as done, if the teacher asks for that; otherwise it does not count |
| Handout | A file of the class | same |
| Note or link | A message, a web page | same |

An exercise asks *all words* of its kanji, *only readable ones* (every kanji in the word is taught by
then; what a new unit starts with), or those picked. The rule is in `Deck.vocab_in` and `deckVocab`,
held together by `data/selection-fixtures.json`. A step is added, changed, duplicated, moved and deleted
on its own line of the plan. *Add next unit* continues with the kanji not planned yet, the way the last
units went.

A unit opens to the students right away, on a date, or stays closed until the teacher gives it one.

- **A unit or a step can wait** for units and steps before it, until they are done or, if the teacher
  says so, only handed in; a step also for a date. Each student gets it as soon as they are there. Only
  what comes before can be waited for, so nothing locks itself, and a move that would break this is
  refused. The teacher sees how many students each one holds back. What was met offline opens
  with the next sync. (`app/services/unit_access.py`)
- **Units open by themselves.** The server decides whether a unit is open each time it is asked, so
  there is no job to run. A page left open reads the class again when the next unit opens; a device
  that was offline has it after its next sync.
- **A closed unit shows students its title and what opens it**, never what is in it; a closed step, only its
  title and kind as well. Homework and tests in them are
  missing from their lists and cannot be read or started. Work finished before a unit was closed again
  is still filed.
- **Decks are not locked, only units.** Courses are public, and a deck of the teacher's own is shared
  with the class as soon as it is in any unit, closed ones too, so students can find it on the
  Practise page. The editor says so.
- **The unit marked Now** is the open one whose date came last, or the first open one when none has a
  date. Practise starts on its lessons or kanji.
- **Homework and tests outside any unit** work as they always did, and students see them under the
  units too. Someone in two classes gets homework set for both as soon as one of them opens it.
- **A test that shows its answers when it closes** needs a deadline before its unit can open; while the
  unit has no date it may be missing.

More units can be made at once with *Plan from an ordering*. *A week later* moves a unit and every later one that has not opened yet,
with the dates of their homework and tests (except those set for other classes too). Deleting a unit
that holds homework or tests asks whether to keep them. The rules are in `app/models/curriculum.py`
and `app/services/curriculum_service.py`.

**Handouts** are on a tab of their own: PDF, pictures, recordings, Word, Excel and PowerPoint, told by
their content and not their name; SVG, HTML and files with macros are refused. Students see the files of steps
open to them and those marked *Always available*. Files are private: opening one asks the server for a
signed link that works for five minutes. They are uploaded in a web browser, can be renamed, and need a connection. The
limits are `KANTANJI_CLASS_FILE_MAX_BYTES` (20 MB; `frontend/nginx.conf` has a limit too) and
`KANTANJI_CLASS_FILES_QUOTA` (500 MB for all of a teacher's files), the folder
`KANTANJI_CLASS_FILES_DIR` (in Docker the volume `kantanji-class-files`; back it up with the database).
Copying a class shares the content, which is deleted with the last class that has it.
(`app/services/class_file_service.py`)

**What is done** is worked out from what is recorded anyway (`app/services/unit_progress.py`), so
answers from before the unit existed count too. A student sees how far each unit is,
the teacher how many students have finished it.

**Copying a class** makes a new one with the same units, homework, tests, handouts and shared decks, for the
next term. Students, results and the join code never come along, and every homework and test is a new
one, so changing either class leaves the other alone. The teacher chooses how the dates move, then sees
every date before anything is made, and can change it:

| Dates | What happens |
| --- | --- |
| Match weekdays (default) | Everything moves by whole weeks; the first unit opens on its weekday, on the start day or right after it |
| Same spacing | Everything moves by the same number of days; the first unit opens on the start day |
| Fit to start and end | Weeks are spread out or squeezed. Weekdays stay while there is room, the order always does. Homework and tests keep their distance from their unit |
| No dates | Every unit waits to be scheduled, those outside any unit in one of their own, and deadlines are left out |

The time of day stays the same in the teacher's time zone, also over a change to summer time
(`app/services/curriculum_dates.py`).

For a teacher:
- **Writing** either one is a page of its own, opened from the button in the header ("New homework"
  or "New test").
- **Parts are edited in place**, one line each, and can be moved, duplicated and removed. Nothing is
  saved until the whole of it is.
- **A personal deck is shared by itself** with the classes that get an exercise from it.
- **Classes are chosen from a dropdown with a search box**, several at once, for homework as for
  tests. On the cards they show as tags. A student is only told about the classes they are in.
- **Homework can be set for several classes**, and **edited** afterwards: title, classes,
  parts, deadline and pass mark. Attempts at a part that stays keep their marks.
- **Every card has the same buttons**, Edit and a soft-red Delete; a template also has "Use as a
  starting point".
- **Results are folded away** under "Results · N students". Opening them lists each student's
  best attempt; clicking a student lists every attempt they made, with its date, score, and
  whether it passed, was late or was done offline.

A typed question can accept **more than one answer**:
- its model answer;
- the model answer **written in kana**, worked out from the library when the test is saved
  (学生 → がくせい);
- any number of further answers, each plain text or a **regular expression**.

Plain answers keep the half point for one character off. A regular expression must match the whole
answer, case ignored but katakana and hiragana told apart, and runs with a timeout (the `regex` package), so a careless pattern cannot
stall the server. The editor shows what a sample answer would score, graded by the server's own
code. An answer in Latin letters gets a plain text box instead of the romaji → kana one.

The answer key never reaches a student. They get the questions with `expected_text`, the kana form,
the extra answers and `is_correct` stripped out. After handing in, they see only the answer they were
compared with, never a pattern.

#### Guided classes (public classes)

**Every course of the library has a guided class**, open to anyone without a teacher or a code. The
library sync makes it (`app/services/public_classes.py`): one unit to each lesson of the course, each with
three exercises (word → meaning, word → reading, meaning → word) and a **checkpoint**, homework of the first
two exercises, ten questions each, passed at 80 % on average. A unit opens to a learner once they pass the
checkpoint of the one before, so there are no dates: everyone goes at their own pace, and the class is at
the last unit open to them.

- **Joining:** the Classes page lists the guided classes under your own, the one of your learning order
  first (`GET /classrooms/public`, `POST /classrooms/{id}/enrol`). Joining one that follows another order
  says first what that means: while you are in it, new kanji come from its course; what you know stays
  known; your own order comes back when you leave it. The same note stays at the top of any class whose
  order differs from yours.
- **Where you start:** right after joining, and later from the class page, you pick the unit you start at
  (`PUT /classrooms/{id}/start`, with a unit or with the kanji to start from). Units before it count as
  known: they open without their checkpoints, are marked so in the plan, and only come back in reviews,
  never as new cards.
- **From the first choice of an order:** after picking a course and the kanji to start from, a learner is
  offered to follow its guided class; it is joined and entered, starting at the unit of that kanji.
- **In the plan** a checkpoint is marked as one (any step a later unit waits for), and the unit you are at
  says to pass it to open the next one.
- **Nobody is told who is in a guided class**, not even an admin: only how many learners it has. Its join
  code is never sent, and its class statistics are refused.
- **Who owns it:** a system account, the *curator*, which nobody can sign in as (its password hash matches
  nothing). **Admins act for it**: they can add units and steps to a guided class with the usual routes.
  What they add, and a generated step they change, is theirs: the next sync keeps it as it is, and units an
  admin added stay after the lesson they were placed behind. Generated units and steps follow the course:
  a lesson's new name or kanji reach its unit, and a lesson the course drops takes its unit and checkpoint
  with it.
- **A course leaving the library** closes its guided class: its learners keep it, nobody new can join.
- **Demo learners** (`python -m app.cli seed-learners`, development only, refused where
  `KANTANJI_SEED_DEMO_USER` is off), all with the demo student's password: `learner_new` (has chosen
  nothing), `learner_order` (follows the first course alone), `learner_guided` (at the first unit of its
  guided class), `learner_passed` (passed two checkpoints), `learner_placed` (starts at the fourth unit) and
  `learner_other` (follows the second course but has entered the first one's class). Running it again puts
  them back there.
- Not yet: a placement test to find where to start, and admin editing in the app (only through the API).

### Statistics

Every answer the server grades is recorded: practice synced from a device, homework, and each
question of a test. From those answers the app works out how someone is doing.

- **My progress** (in the menu) is your own, in three parts:
  - **Problems**: the words going wrong, your kanji grouped as **weak**, **still learning**,
    **strong**, or **too few answers to judge**, and your common mistakes. Pick a kanji for its words,
    the mistakes made on it, and what it was mixed up with. **Practise these** starts a set of up to 20
    of what is listed, in an exercise you choose.
  - **What you know**: the chart of the Practise page, per skill, with the words of each step.
  - **Activity**: answers and accuracy over time, per exercise, a streak of practised days, and the
    flash cards you looked at. Cards are in no accuracy; how you marked them is shown to you alone.
- **Common mistakes** are sorted into kinds, each shown with real examples:
  - another reading of the kanji (なまと for 生徒);
  - a missing or extra ゛/゜;
  - a missing っ;
  - a missing or extra long vowel;
  - small ゃゅょ written full-size;
  - the right kana in the other script (てれび for テレビ);
  - in the choice exercises, a word mixed up with one sharing a kanji (学生 ↔ 先生) or read the
    same way (橋 ↔ 箸).
- **A mistake counts only against the kanji it fell on**: 一年生 read いちねんしょう is a miss for 生,
  not for 一 or 年, because the furigana say which part of the reading belongs to which kanji.
- **A teacher sees each class**, on the Progress tab of the Classes page, with the same Problems and
  Activity, but never what a student knows by the schedule or how they marked a card:
  - **kanji to revisit**: those at least a third of the students who practised them are weak on;
  - the class's common mistakes and mix-ups;
  - accuracy per **lesson** once a course is chosen;
  - one row per student, flagging anyone who has not practised for a week, has low accuracy, or is
    getting worse. Each student opens to their full statistics.
- **A test's question analysis** (Classes → Tests) shows how each question went and the wrong
  answers given most often.
- **Filters:** 7, 30 or 90 days, a year, or all time; one deck's kanji and one of its lessons; and one
  exercise. Under *More filters*: the skill, where the answers were given, a kind of mistake, and tags
  of the deck's words. My progress can also be limited to what one class studies.
- **Offline, My progress shows what the last sync saved**, with its date. Every sync saves each
  period across all decks and for the class being studied for; a view of one deck is saved when it is
  opened online. The kind of mistake works on a saved copy; the other filters need a connection, as do
  a class's, a student's and a test's statistics.

**Who sees what.** A teacher sees a student's results **from the day they joined the class**, and
only while they are in it. Students are told so when they join and on the class page. Deleting an
account deletes its answers.

Statistics start empty: answers were not stored before. `python -m app.cli seed-stats` fills a demo
class with six weeks of made-up practice, for development.

### Languages and themes

The whole interface is available in **English and Czech**, picked up from the device on first run
and switchable in Settings. `src/i18n/en.ts` is the source of truth for the key set and `cs.ts` is
typed against it, so a missing Czech translation is a compile error rather than an English string
leaking into the UI.

A request the server refuses for not fitting its schema (a password too short, a name too long) is
worded on the device, per field and in the app's language: "Your password needs at least 8
characters." The server's own refusals ("Incorrect username or password.") are still English in both
languages.

Appearance has two independent axes, both saved on the device:

- **Light / dark / follow the system** — there is also a quick toggle in the header.
- **Four colour themes** — Indigo (the original), Blue, Green and Sand. Each ships its own light
  and dark palette, with the greys tinted towards the accent rather than shared, so switching
  changes the whole feel of the page rather than just recolouring the buttons.

### The library comes from KanjiBase

The shared library is **synced from KanjiBase**, the reviewed kanji database that runs in the same
server at `/db/` (see [kanjibase/README.md](kanjibase/README.md)). Each published **course**
becomes one library deck, with its **lessons as sections**:

- Custom practice and homework can take whole courses or chosen lessons.
- Homework can be set for chosen lessons and that same level; the server checks a student's attempt
  practised exactly those.
- **Links back to KanjiBase:** a pencil opens a record in KanjiBase in a new tab, with no sign-in
  needed to look at it. In practice it appears once a word from KanjiBase is answered and opens the
  word's row on its kanji's page (`/db/entity/<id>`). In the deck builder it sits in the top-right
  corner of a kanji's word picker and opens the kanji's page (`/db/kanji/<kanji>`), for a course's
  kanji or one with words from KanjiBase. Words and kanji of your own get none. Every word carries
  the id of its KanjiBase word (`kb_entity_id` in a deck's JSON) for this.
- In the deck builder, a whole lesson can be ticked in one go. Every word sits in its own lesson:
  an imported deck's words without kanji show up lesson by lesson, not in one pile.
- Every word carries its meanings in **each of KanjiBase's languages** (Czech, English, Croatian).
  Settings → *Meanings shown in* picks one: by default the app's own, but any language the courses
  have will do, whether or not the interface is translated into it. Practice is graded in the
  language it was shown in.
- Settings → *Japanese words are written* (preference `script`, the same on every device): **always
  in kanji** (the default), **in the kanji I know**, or **in kana only**. "Known" is everything up to
  where the learner studies in each deck (before their start, what they learned, the decks they are
  learning now, a class's opened units) and any kanji met in practice (`lib/script.ts`,
  `ScriptContext`). A part of a word in a kanji not allowed is shown as its furigana, in kana; only
  the display changes, never what is asked or graded. Where the kanji is what is asked about (a word
  whose reading is typed, a kanji card, drawing) it is shown as written. Words shown through `Ruby`,
  the reader, the memory list and favourites follow it; editing tools (deck editor, the word lists
  of a class) show words as they are stored.
  Kana standing in for a kanji is drawn lightly muted with a dotted underline, and joins the kana
  beside it into one word, so a line never breaks inside it.
- Settings → *Furigana on a card* (`furigana` in the same preference): **when I tap** (the default)
  hides a flash card's furigana until a tap anywhere on it that is not a button, as an Anki card does
  (`FuriganaArea`); turning the card hides it again. **Always shown** keeps it on.
- Languages are **strict**: a course word without a meaning in the chosen language does not exist in
  it. It is not asked, not offered as an answer and not accepted from a device; the same goes for
  its notes and examples. A word of a deck of your own falls back to its own meaning. The rule is
  `VocabItem.meaning_in` and `meaningOf`, held together by `data/meaning-fixtures.json`. Course and
  lesson **names** are labels, so a missing one shows the primary name.
- A course that is not complete in the chosen language says so on the Decks page ("Croatian: 62 %
  translated, the rest is not asked", `coverageNote` in `lib/languages.ts`). With
  too few words to practise, it cannot be started, and the page says why.
- **A class has a language**, chosen when it is made and changed in its settings. New homework follows it
  (for several classes, each one's); for a class without one, or a course not kept in it, the language
  the course is written in. A test is typed by the teacher, so its editor only names the class's
  language. Changing it leaves homework already set alone.
- **The teacher sets which languages homework allows**: the class's, unless others are ticked. The editor says how many words each has to ask. The student chooses among them
  on the homework's card, which says how many of the words a language is missing; those are not
  asked. The server refuses an attempt in any other language. Homework set before there was a choice
  allows every language of its deck.
- Once a word is answered, practice and deck homework show its KanjiBase **notes and example
  sentences**, when there are any in that language. A teacher's test never does.

**Every merge reaches students.** The app polls KanjiBase (every 15 minutes by default) and applies
a course whenever something new has been merged there, so a reviewed edit reaches students within
about a quarter of an hour, with no release needed. KanjiBase's app endpoints serve only its latest
release, so the app builds the course itself from KanjiBase's latest data (`GET /export`) with
KanjiBase's own code, unchanged: the result is the document KanjiBase's `app.json` would serve for
that revision (`backend/app/services/kanjibase_latest.py`, checked by `library_sync_test.py`). The
3 MB export is downloaded only when something new was merged. `KANTANJI_KANJIBASE_FOLLOW=release`
brings back the old way, where only tagged releases reach students, in deliberate batches.
KanjiBase's downloads (PDF, Anki) follow its releases either way.

**Nothing built on the library breaks when it changes.** A KanjiBase word maps to the same row id on
every sync (derived from its KanjiBase id), so an edit updates it **in place**. Learners' custom
decks, homework and practice queued offline keep pointing at it. Only a word KanjiBase actually
deleted leaves a custom deck. A course taken off the catalogue is archived: hidden from the list,
but still resolvable for everything that refers to it.

```bash
python -m app.cli sync-library [--force]     # sync now instead of waiting for the next poll
python dev_seed_kanjibase.py --password …    # development: load the sample course into KanjiBase
```

`GET /api/v1/admin/library` shows what the library follows, the KanjiBase revision (and release, if it
is one) each library deck was synced from and what the last sync did, and
`POST /api/v1/admin/library/sync` syncs on demand (admins only).

There is **no other source**: the old `data/decks/*.json` deck is gone, and the library decks it
once seeded were removed by a migration. For development and the test suites a sample course ships in
**KanjiBase's own document format**, `kanjibase/data/samples/elementary-1-80.json` (80 kanji, 8
lessons, 486 words). `dev_seed_kanjibase.py` proposes, merges and releases it through KanjiBase's
public API. The test suites do the same against an in-process KanjiBase (`backend/testlib.py`).

### Deleting your account

Settings → *Delete account* deletes the account and everything in it, for good:

- decks, the garden and bamboo, homework results, and whatever was still waiting to sync;
- for a teacher, also the classes they run, with those classes' homework and tests.

It asks for the password first, the way changing it does, so a borrowed unlocked session is not
enough. The dialog says plainly what will be lost (more for a teacher). The device's local copy is
deleted too, as on sign-out, and the account's token stops working at once. The only administrator
cannot delete themselves; making someone else an administrator comes first.

### Custom decks

Assemble a deck by picking **whole kanji**, **individual words**, or any mix of the two, out of
**one or more decks**: library courses and your own imports (also ones a teacher shared with your
class). A kanji taken from two decks is one kanji in yours, with the words of both; a KanjiBase word
two courses share is listed once. Selections are stored as references, not copies, so a deck stays a
few hundred bytes and cannot drift from its sources.

A custom deck is never a source itself, so every deck is at most one step from its content: no
chains, no loops. The database enforces that too, with a trigger. Taking a source away asks first and
drops what you picked from it; deleting a source drops it from every deck built on it, and a deck left
with no source at all goes with it.

A custom deck can be split into **lessons of its own**, like a course. **Lessons** in the builder's
bottom bar opens a dialog to name, order, add and remove them. Each kanji tile then has a menu for
its lesson, and so do a lesson's words without kanji and each of the sources' lessons as a whole
(that one acts on what is picked from it, or picks all of it). Choosing a lesson for a kanji that is
not picked picks it. A kanji is in one lesson whichever deck it came from; one in no lesson is still
in the deck. The Practise page and the homework editor then offer the deck's lessons as they do a
course's. A deck with none is one list, as before.

### Words without kanji

KanjiBase lets a word be written without kanji (あっさり), optionally **anchored** to the kanji it is
taught with. An anchored word reaches a library course under that kanji, in its lesson, at level 0. A
word with no anchor belongs to no course, so it does not reach the library.

A deck of your own keeps such words in its **kana section** (shown as かな): a JSON entry with an empty
`kanji`, or sheet rows without one (`tango;あっさり;imi;lehce`). A sheet's `anchor;味;tango;あじわう;…`
row files the word under 味 instead, as KanjiBase does.

### Word tags

A word may carry **tags**, all optional. They come in groups:

| Group | Tags | Shown as |
| --- | --- | --- |
| Word type | KanjiBase's nine grammar labels | ichidan, godan, transitive, intransitive, する verb, い- and な-adjective, irregular reading, noun |
| Genki | `genki:L00`…`genki:L23` | Genki lesson 3 |
| JLPT | `jlpt:N5`…`jlpt:N1` | JLPT N5 |
| WaniKani | `wk:1`…`wk:60` | WaniKani level 12 |
| Other | anything else: KanjiBase's free tags, a deck's own (*food*) | as written |

- **From KanjiBase:** a word's grammar labels and its tags (lists and free ones) arrive with the
  library as one list, at every sync. Names follow the rule in the table, so a tag added or
  renamed in KanjiBase shows up with no change here. KanjiBase also tags **kanji** (their JLPT
  and WaniKani level): the deck builder shows them on each kanji and finds kanji by them.
- **Your own decks** can have any tag besides, from a file or typed in the editors. KanjiBase's
  nine are always a tap away there, under *KanjiBase tags* on each word.

**Where they are used:**
- **Practice:** the Practise page offers the tags of the words the chosen lessons put in play,
  grouped, with how many words carry each, and a search once there
  are many. **Within a group any chosen tag will do; across groups, all of them:** *Genki lesson 3*
  + *godan* asks the godan verbs of lesson 3.
- **Homework:** the homework editor offers the same filter, and the server checks an attempt
  practised the tags the teacher set.
- **Offline:** the filter works offline like the lesson filter. The device and the server draw the
  same pool: `data/tag-filter-fixtures.json` holds both to the same answers, and `check:sync`
  plays a session across two groups.
- **A development KanjiBase** can borrow tags from the public one:
  `python -m app.cli seed-word-tags` (then `sync-library`).

**In files:**
- **JSON:** a word's `labels` (or `tags`): a list, or a comma-separated string.
- **CSV:** `raberu`, as in KanjiBase's sheets, or `tag`, each repeatable.
- **Export** writes them back.

### Decks

**Decks** (in the menu, `#/myDecks`) is the one place for decks. It works offline from what is on
the device, except for changing decks.

**An order is a group of decks.** KanjiBase's order is stored as one deck with lessons, and each of those
is a deck to the learner (`src/lib/deckUnits.ts`). It is at the top, deck by deck, with how much of each you know.

**The order and the kanji you start from are chosen once**, on the Practise or the Decks page. The app offers
the place after what it knows about you, for example from Anki. The kanji before it count as known: they
never come as new, but can still be practised on purpose. Changing it is in *Settings*, **Learning
order**, behind a warning, as other words then come as new. What you know, statistics and stars stay. You
can also do without an order and learn only the decks you pick.

**New words come only from the decks marked *Learning***, the order's first and in its sequence. At the start
that is the deck with your starting kanji. What you already know comes back from any deck. Once you know the
decks you are learning (80 % of a deck remembered for a week or longer), the app offers the next one of the
order; nothing new starts by itself, and nothing new is offered before you have chosen.

**In a class** its ordering takes this place, at the deck its current unit is at, and which decks are learned
is the class's to say. Your own choice applies again once you leave it.

The choices are the preferences `order` and `activeDecks`.

**My decks** lists your own with how much of each you know and how many of its kanji are behind you in
the order. They are sorted by their place in the order, by when you practised them, by progress or by name. **Shared decks** lists the
others by where they come from: KanjiBase's courses, then each class. It says how much is known, never
how much waits (principle 9).

- **Add** offers everything that brings something in: a word, a new deck, a deck from a file or from Anki.
- **Practise** opens *Custom practice* on that deck, also one your class does not study.
- **A deck's name opens it.** An imported deck of your own opens to be edited (see below); a deck of an
  order, a shared one, or one built from others opens to be looked at, with the same rows. **Edit** on a
  built deck opens the page that picks its kanji and words.
- **Select decks** picks several of your own, to practise together, learn or stop learning, merge or delete.
- **New deck** opens that picking page: a new deck put together from courses and your imports,
  lesson by lesson, and split into lessons of its own if you like.
  The decks it takes from are found by name in its **Built from** search box; taking out one
  that something was picked from asks first.
- **Delete** first asks the server what uses the deck (`GET /decks/{id}/usage`), and the
  confirmation lists what will stop working: the classes it is shared with, your decks built from
  it (deleted with it if built from it alone), other people's, homework on it, devices' copies and
  unsynced practice, and the statistics.

**A deck is a list of rows**, one tab for words and one for kanji: what each means, its lesson and tags, how well
you know it and when you last practised it. Rows are sorted by any of these, searched and filtered.
- **Tapping a row** opens that entry alone, with *Previous* and *Next*: a word with its meanings, tags and
  link to KanjiBase; a kanji with its readings and meaning, KanjiBase's beside them to follow or
  copy from, and its words. Meanings are in the library's primary language, or in it **and any other** language
  of the courses; languages not on screen are kept as they are.
- **Picking rows** offers what can be done with all of them: practise, star, move or copy to another deck,
  tags, lesson, link to KanjiBase, delete. A word with kanji goes into a lesson with its kanji.
- **Add a word** puts it under a kanji it has. **Add the kanji** looks kanji up in KanjiBase
  at once, so they follow KanjiBase's readings and meaning and offer its words. Kana that looks
  like a kanji is caught: ニ for 二, ー for 一, with the kanji offered instead.
- **Lessons** are named, ordered, added and removed. Custom practice and the homework editor then offer them
  as they do a course's.

Changes are a draft until *Save changes*, and *Discard changes* undoes them. Moving, copying and linking change the saved
deck, so they ask for the draft to be saved first.

**Moving and merging keep what you know.** Words keep their rows, so progress, stars and decks built from
them go on (`backend/app/services/deck_words.py`). A word both decks have is kept once: the row linked to KanjiBase, or the one
already there, takes over what is known about the other. Merging puts decks into the first one, each
as a lesson, with the lessons they have, or without; classes and homework that used the others lose them, which the
dialog says first. A copy of a word that KanjiBase has shares its progress; a copy of any other word starts anew.

**Copies of KanjiBase's decks.** An own deck whose words are at least nine tenths in one order is marked *KanjiBase has this
deck*. **Replace…** gives it up for the order's: the dialog shows which decks of the order have the words, to
learn from then on; every word the order lacks, each to go into a new deck, into one of yours, to be
linked to a KanjiBase word, or deleted, with nothing chosen beforehand; and on request the texts of yours that
KanjiBase's replace. Progress and stars go on under KanjiBase's words, and decks built from the copy
keep them. The server compares again before it changes anything, and refuses when a word was not decided
about (`backend/app/services/kanjibase_copies.py`).

**Saving updates the deck in place.** Every word keeps its id, so custom decks built on the deck,
homework set on it and practice still waiting to sync keep working. Only words the editor was
opened with can be deleted by it, so one added meanwhile, from a phone say, stays. Courses are
edited in KanjiBase; decks you built from others, on the picking page.

### Adding a word

**Add a word** (*Decks*, **Add**, or `#/addWord`) puts a word met somewhere else into a deck of your own.
Type it, or **Paste** what you copied; of a longer text, the page lists the words to choose from.
- **The deck** is the one used last, on any of your devices. The first time you choose one, or name
  a new one. Only decks that hold words themselves are offered: imported ones and those made here.
  Courses, decks of a class and decks built from others are not.
- **KanjiBase** is searched as you type, all of it and not only what a course teaches. Where it has
  the word, you take its text or keep your own reading and meaning; either way the two are linked,
  and your last answer is the next default (at first, KanjiBase's text). If it has no such word, you
  can search it by hand for one to link, or add yours as it is.
- The word goes under the first of its kanji the deck has, else under a new one; a word without
  kanji joins those. A word the deck has already is not added twice.
- **Offline** it is queued like practice. Only the downloaded courses are searched then, and the word
  can be practised after the next sync.

**Suggesting it to KanjiBase.** Where KanjiBase has no such word you can suggest yours (off for every
word, as it becomes public). KanTanJi sends it in the background, as a proposal by "KanTanJi
learner": who suggested it is not said, there or in the text. Two learners' same word is one
proposal, and at most `KANTANJI_WORD_PROPOSALS_PER_DAY` of a learner's words go in a day; the rest
wait. What became of it shows on Home and on this page:
- **accepted**: you take KanjiBase's text or keep yours. Nothing in your deck changes before that;
- **not taken**: the word stays as it is, and can be linked to another one KanjiBase has.

Any word of an imported deck can be linked in its editor too (**Link to KanjiBase**). Linking
gives the word KanjiBase's name in the statistics, the schedule and the stars, of everybody who
practised it, so nothing learned about it is lost.

**From another app**, in the installed app (not in Expo Go or a browser), without copying:
- **Android**: select the text and choose **Add to KanTanJi** in the selection menu, or share it there.
- **iOS**: select it, **Share…**, KanTanJi. iOS lets no app add to its selection menu.

It opens the page with the text filled in, after signing in if need be. Nothing is added until you
press the button.

### Moving over from Anki

*Decks*, **Add**, **Bring decks from Anki** (`#/ankiImport`) takes an export with its scheduling, an
`.apkg` or a `.colpkg` in the old or the new format. It shows what it recognised before anything is kept.

**Recognising cards** (`backend/app/services/anki_match.py`), by the first that fits:
1. **The id a KanTanJi pack gave the card**, made of its content (`星kanji`, `星.流星tango`, `-rev` for the
   reverse card; the first packs named a kanji `星`). KanjiBase keeps these ids, so an old, rearranged or
   rewritten pack is recognised. The id of the note *type* proves nothing: other decks use the same one.
2. **The word and its reading**, in the ways decks write them: `風邪[かぜ]`, `調子 (ちょうし)`, ruby, a field
   for the reading, or the reading at the start of the answer.
3. **The word alone**, when KanjiBase has only one written so. With several, or another reading, you are asked.
4. **A single kanji** without a reading. Anything else is a word of your own; when it lacks a reading,
   KanjiBase's dictionary gives it if there is only one.

Which field is the word, the reading and the meaning is guessed from what is in them, and can be
changed on the page. Whole sentences and blank cards are counted and left out. A second file can supply
the text of cards that are blank in the first.

**Every other field** with text is kept as a note on the word (`notes`, in the deck's meaning language),
labelled with the field's name, in the note type's order. Ruby and `漢字[かんじ]` become the app's furigana
markup. A turned flash card shows them as Anki does, the name in bold and the text below, under the
examples. A deck imported before this keeps none: import it again to have them.

**Furigana over each kanji.** A deck imported from Anki or a file, and a word added by hand, often
gives a reading for a run of kanji at once (`自分` + `じぶん`). On the way in it is split over the
kanji (`app/services/furigana_split.py`, with KanjiBase's `kanjibase/external/alignment.py`): by the
dictionary when it knows the word (`自<じ>分<ぶん>`), else by the only way the kanji's own readings
fit, rendaku and a small っ included (`お伽<とぎ>噺<ばなし>`). A run read as a whole (`一日`,
`大人`) stays whole. A split from the kanji's readings is a guess: the word keeps `furigana_auto`,
and its card says so lightly with **Looks right**, until the learner confirms or corrects it
(`PATCH /words/{id}` clears it). Words copied from KanjiBase keep KanjiBase's furigana.

**For each deck** you take one of these:
- **KanjiBase's deck**, suggested when an order has nearly all of its words: the progress is taken over, the order's
  decks become the ones you learn, and only words the order lacks make a small deck of yours;
- the **progress only**, suggested when KanjiBase has nearly all of it, but no order does;
- the **progress and a deck of your own**, with the other words too;
- **nothing**.

Words of a deck made this way
are recognised in the next export.

**Reviews become part of the schedule** and of *What you know*: *Again* is a wrong answer, *Hard* half,
*Good* and *Easy* right. A card showing the word trains the meaning, one showing the meaning trains
recall. They are kept in `imported_reviews`, apart from the answers given here, so statistics, bamboo,
streaks and "done for today" do not count them. Each has Anki's own id, so taking over again adds only new
ones and Anki can be used alongside.

The file is read as data: its media stay packed, card HTML is only turned into text, and its size is
limited packed and unpacked. KanjiBase has to be reachable.

### Importing a deck file

`POST /api/v1/decks/import` turns a deck file into a **personal** deck you can practise. The page
for it is *Decks*, **Add**, **Import a deck** (`#/import`). It takes either:
- the app's JSON;
- a **CSV sheet** in the original spreadsheet format, as Excel exports it: rows of key/value pairs
  such as `kanji;一;tango;一<いち>;imi;jedna`.

`POST /api/v1/decks/import/preview` reads the file without saving it: a sheet into the same JSON
document, with the counts and any broken rows (`/decks/import/csv` still does just that part). `,`, `;` and tab separators are recognised, and a
file is decoded as UTF-8, Shift_JIS or windows-1250. A sheet whose Japanese Excel turned into `?` is
answered with a reminder to save as *CSV UTF-8*.

**Review and edit before importing.** Once the server has read the file, the page lists its words and kanji as
**rows**, edited like those of a deck of yours (see *Decks*). **Leave out** drops a kanji and its words from the import.

**Matching against KanjiBase.** The preview also compares every kanji with the library, which is
KanjiBase's reviewed data as last synced, and shows KanjiBase's readings, meaning and words **next to
the file's** for each one it has — also where they are the same. For readings and meaning, a
*Mine / KanjiBase* switch:
- **KanjiBase**: nothing is copied; the deck keeps none of its own for that kanji and shows
  KanjiBase's, following its later changes. The default where the file's are the same or missing;
- **Mine**: the fields, as edited, are the deck's own. The default where the file's differ.
  *Copy into mine* fills the fields with KanjiBase's, to edit from there.

KanjiBase's **words** the file lacks can be ticked in, one by one or all at once; they are copied in
with every language's meanings. Kanji picked together get the same choice.

The import matches the library again itself, so only the server's own data is ever taken.

**An import never changes anyone else's data.** A file's readings and meaning for a kanji are kept on
that deck; the shared kanji rows are KanjiBase's, written only by the library sync. (An import used to
overwrite them, changing the library's readings for every user.)

The shared library is no longer reachable this way: it comes only from KanjiBase, where content is
reviewed. `as_library` is refused with 403 for everyone, administrators included,
rather than leaving a second, unreviewed way into the library.

### Offline-first

The learner's side of the app works **from the device first**, on a phone and in a browser alike.
The server is where things are kept and shared; the device holds a working copy of everything a
student needs and syncs it.

| Works offline | Needs a connection |
| --- | --- |
| Every deck in your list — downloaded automatically, no "save" button | Tests and custom questions (the answer key never leaves the server) |
| Adding a word to a deck of your own; it is in the deck after the sync | Searching all of KanjiBase for it |
| Practice, every exercise — and **it counts**: bamboo and garden care are paid when it syncs | Deck builder, JSON import |
| Exercises in homework — filed with the teacher on sync, **dated when you finished it** | Changing a class, its Students and Progress tabs, a teacher's tests and the editors |
| The garden — buy, place, move, change the ground; it wilts and recovers on the device | Signing in for the first time |
| The Reader, from the downloaded decks | Opening and buying chests, combining cards (the server rolls the draw), claiming cards from practice |
| The card collection, as of the last sync — browse, search, filter | A class's, a student's and a test's statistics |
| Every set on the Practise page, starring, and drawing kanji; the strokes of the decks being learned come with a sync | |
| *My progress*, as of the last sync — every period, for all study and the class studied for; one deck once opened online | |
| Your classes and their curricula, and entering another class | A unit that opened since the last sync |

**How it fits together**

- **Two kinds of local data.** *Snapshots* are copies of server data (decks, garden, classes, homework list, the schedule);
  a sync overwrites them. The *outbox* is what you did on the device — a finished practice, a
  lantern placed, a step of a class marked as done, a class chosen — in order, each with an id generated on the device. What you
  chose is not counted in *N to sync*.
- **Sync = push, then pull.** The outbox goes to `POST /api/v1/sync` in batches; the server keeps a
  receipt per id, so resending is harmless, and it **re-grades** practice from the raw answers rather
  than trusting a score. Then every deck, and the card collection, is re-checked with
  `If-None-Match` — an unchanged one costs an empty `304` — and the garden, the chests, your
  classes and choices, the homework and test lists and *My progress* (each period) are fetched
  again. A change made while a sync runs is handed in by another right after it.
- **When it syncs.** Settings → *Sync automatically*: **On Wi-Fi** (default), **On any connection**,
  or **Only when I ask**. On mobile data with the default, changes wait and the header shows
  *☁ N to sync* — tap it to sync now. Automatic syncs happen on reconnecting, on returning to the
  app, at start-up, and a couple of seconds after each change.
- **A quiet header** (`lib/syncBadge.ts`). A sync that goes well says nothing; the header speaks
  only when signing in is needed, the server refused a sync, a sync runs over 10 s, or changes wait
  (offline, or for Wi-Fi). Offline, the yellow notice explains itself the first time for each user;
  after that the header's offline icon says it, and tapping it opens the notice. A button that needs
  the server (`online` on `Button`) is greyed with the offline icon rather than a line of text
  beside it; a screen reader still hears why.
- **Where it is stored.** One database per account: **SQLite** (`expo-sqlite`) on a phone,
  **IndexedDB** in a browser. A student's whole working set is well under 1 MB (the 486-word
  library deck is 139 KB). Signing out deletes it — after warning if anything has not synced.
- **The web app is a PWA.** A Workbox service worker caches the app itself, so the browser can start
  Kantanji with no connection, and the site can be installed. Service workers need a secure
  context, so this works on `https://` or `http://localhost` — not over a plain-http LAN address.

Settings has an **offline pin** that forces the app offline while your connection stays up, for
trying all this without a flight-mode switch.

### Tests

A teacher writes a test on its own page, chooses **which classes** sit it (any number), and
optionally **when it opens** and **its deadline**. After the deadline nobody can start it; an
attempt already under way can still be handed in. A test set for no class at all is a **template**: it is tagged as one,
no student can see it, and it exists to be copied — starting a new test from a template prefills its
parts and leaves the template untouched.

A test is sat as a **whole paper**: you can move back and forth between questions and change your
answers, nothing says whether an answer is right, a reading or a handout stays above the questions it belongs to, and the last question offers **Hand in** behind a
confirmation. Only then is it marked, and a paper cannot be handed in twice.

That is enforced on the server, not just in the UI — `POST /quiz/sessions/{id}/answers` (which
replies with the correct option) refuses a test session outright, so the key cannot be read one
question at a time. A paper can be read and handed in only by whoever started it. Papers under way are
kept in the database, so a restart of the server loses none; one left alone for a week is cleared away.
The answers themselves stay in the open page until they are handed in.

The Work tab of the teacher's Classes page shows who has sat each test — *4 of 12 have sat this*,
then (folded away) each student's best score and attempt count, the same information homework
gives. Re-sitting can only help: the standing is the best attempt.

Students find tests on the **Work** tab of the Classes page and in their unit. Before a test opens they can see that
it exists and when, but cannot start it, and the same after it closes; both gates are enforced on
the server, so knowing a test's id is not enough to read the questions early or sit them late.
Results are recorded against the test, separately from homework submissions.

**After handing in, a student sees the paper**, once the test lets them (see *Attempts and when
answers are shown* below). Under the score, the finished page lists every question:

- the options as they were shown, which one was picked and which was right;
- a typed answer compared with the key kana by kana, as practice shows it;
- what went wrong, in the same mistake kinds as the statistics: a wrong option, voicing marks ゛゜,
  a small っ, a long vowel, and so on.

The **See your answers** button on the test's card, or on homework that is a test, opens the same
list later on the **Results** page. It shows every attempt, newest first. Each paper is stored with
its submission as it was sat, so editing the test afterwards does not change it. Attempts handed in
before papers were kept show only their score.

**A note on each wrong option.** In the editor, each wrong option of a multiple-choice question has
an optional note saying why it is wrong (*That is 一日, いちにち.*). Notes are part of the answer key:
students never see them before handing in, and afterwards they appear under the option in the paper.

**Attempts and when answers are shown.** A test can limit how many times each student may hand it
in (leave the box empty for no limit). It also chooses when students see their answers:

- **When it closes**, the default. Answers come out 30 minutes after the deadline, so a paper still
  under way can be handed in first; after those 30 minutes no paper is accepted. This needs a
  deadline, and saving without one is refused, so a forgotten deadline is noticed instead of the
  answers never coming out.
- **After their last attempt.** This needs a limit on attempts.
- **Right after handing in.** If retakes are allowed, a student can retake it knowing the answers.

The score shows straight away whatever the choice; only the paper waits. The server holds it back
(neither the marks question by question nor the paper is sent), not just the app.

Homework that sets a test follows the same rules, but counts its own attempts and closes at its
own deadline. Such homework, for a test that shows answers on closing, needs a deadline and cannot
be started after it.

Tests from before this keep showing answers straight away if they have no deadline, and show them
on closing if they have one. A refused save is shown at the top of the editor and again next to
the Save button.

### Games

Games talk to KanTanJi only through the **game API** (`docs/ext-api.md`), so a game written for it
runs inside the app or outside it (Unity, a web page, a script) without changes on the server.

- **Inside the app** a game plays on the device (`frontend/src/games/api/local.ts`): offline, with
  no token, from the decks the device holds. A finished session goes into the outbox as a
  `practice.finished` with `game`, and the server grades it again.
- **Outside the app** a game calls `/api/ext/v1` with a **personal token** (Settings → *Apps and
  tokens*, made with your password, shown once, revocable; changing the password revokes them all).
  A token opens that API only, never `/api/v1`. A game can also **connect by code**: it shows a
  code, you enter it in Settings → *Apps* (a link only fills the code in; you approve with your
  password), and the game gets its own token without ever seeing the password.
- **Shop and saves for games:** an app with a catalogue in `data/game-catalogs/<app>.json` may sell
  items for bamboo (scope `spend`, prices from the catalogue only) and keep a save on the server.
  More → *Games* lists the games.
- **The game decides nothing that counts.** It asks for a question about an item in a skill and a
  form; the question is made by the exercise that asks that, the key stays with the server (or the
  device's engine), and an answer counts for what its form proves (`app/exercises/evidence.py`,
  `data/evidence-fixtures.json`): a choice of four or more fully, of three half, of two only in the
  statistics, paid flat. A session names its items only, never their words.
- **Pay:** as practice (combo and mistakes), up to `KANTANJI_GAME_BAMBOO_PER_DAY` for all games
  together per UTC day; past it, playing still teaches. Game answers are recorded with
  `source = "game"` and move the schedule; My progress shows them apart from accuracy.
- **Yashiro** (`games/yashiro/`, Godot 4.8, in progress): a tower defence on the external API, where
  every action asks its own task. Design in [games/yashiro/DESIGN.md](games/yashiro/DESIGN.md),
  structure in [ARCHITECTURE.md](games/yashiro/ARCHITECTURE.md), running and testing in its
  [README](games/yashiro/README.md).

### The garden

Every point pays **10 bamboo** (so a half point pays 5). Spend it in the shop on plants, water,
decorations and animals, from 150 bamboo (a bamboo shoot) to 2250 (a panda). A new account starts
with 500, enough for any one common item. Removing something refunds half its price.

**Practice rewards a run and punishes guessing:**

| Answer | Bamboo | The combo |
| ------ | ------ | --------- |
| Right | 10 × the combo's multiplier: **×1.5** from 3 in a row, **×2** from 6, **×3** from 10 | grows by one |
| One kana off (half a point) | 5 × the multiplier | stays as it is |
| Wrong (or left empty) | **−5**, then −10, then −15 for each further one in a row | is lost |

- Any answer that earns something starts the count of mistakes again.
- Ten right in a row pay 175 instead of 100.
- **A session never ends below zero.** Mistakes cost only what that session earned, so a later
  right answer pays back an earlier mistake (−5, −10, +10, +10, +15 pays 20), and a bad session
  pays 0 instead of taking bamboo you already had. The results show what mistakes actually took.
- A combo lasts one session.
- **Flash cards pay flat**: 5 bamboo a card whatever the rating, for the first 20 cards of a day, with
  no combo and no penalty.
- Homework attempts pay the same way. A teacher's test pays flat, from the paper's total, as it
  gives no feedback answer by answer.
- The device shows each answer's bamboo as it is given ("+15 ×1.5", "−10"), with a combo badge above
  the question. The server pays the same when the session syncs: both run the same rule
  (`practice_payout.py` and `offline/payout.ts`), held to `data/practice-payout-fixtures.json`.
- All the numbers are settings (see [Configuration](#configuration)), sent to the device with the
  garden's rules.

**There is no grid.** The garden is a free-form scene: drop anything anywhere, drag it around, resize
it, and move it in front of or behind its neighbours. Positions are stored as fractions of the scene
rather than pixels, so a layout you built on a phone looks the same on a desktop window. Because
pieces stack, they are designed to compose — the lotus and the koi draw no water of their own, so you
place them on top of a pond. While something is ready to place, a tap goes through the items to the
ground, so a koi tapped onto a pond lands on it.

- **Each item is touched by its drawing, not its square.** An item's touch area is the drawing's
  own bounds plus 5 px all round (`art/bounds.ts`), so a sparrow standing in front of a pine no
  longer hides it. An animal's idle hop or swim carries its touch area along.
- **A dragged item stays under the finger** and stays where it is let go, even while the last move
  is still syncing.
- **Full screen on a phone.** The scene's corner button opens the garden on the whole screen, in
  landscape. On a phone held upright the view is drawn turned, to read with the phone on its side,
  rotation lock or not. If the phone turns the page itself, the turning stops; a button turns it back
  upright. Everything editable on the page works there too: a rail of buttons resizes, restacks and
  removes the selected item, and *Add* opens a strip of the shelf and the shop.
- The chests sit under the garden, so what comes out of one is placed in view.

Four **grounds** to build on: dirt, grass, moss and sand (sand comes raked, karesansui-style).

Twenty-two shop items, each with its own **illustration** rather than an emoji: a pruned pine, a
maple turning, a grove of grown bamboo, a waterfall pouring into its own pool, a stone lantern, a
kadomatsu, a torii gate. Eight of them are **animals** that idle on a loop: a sparrow and a frog
hopping, a dragonfly hovering, a koi drifting, and a cat, a shiba, a deer and a panda swaying.

**Items can also be PNG pictures.** Put `<item id>.png` in `frontend/assets/garden/` (and
optionally `<item id>.unhappy.png` for a neglected garden), then run `npm run garden:images`. A
picture is drawn inside the same SVG as a drawing, so it behaves like one everywhere:
- it fades and leans when the garden is neglected, and has a soft shadow;
- it is moved, resized and stacked the same way, and an animal can idle;
- it is touched by its visible pixels, which the script measures.

Margins round the picture do not matter: it stands on its lowest visible pixel, centred and as big as
fits. Options per item (`foot`, `size`, `shadow`, `motion`) are in `src/config/gardenImages.ts`. A
picture with the id of a drawn item replaces the drawing.

#### The garden notices whether you practise

This is what the garden is for. Go **two days without finishing a practice session** and it starts to
suffer: the colour drains out of everything, plants lean and sag, and the animals close their eyes,
slow right down and look miserable. The ground dries out with them.

Bringing it back takes **three finished sessions**, not one — a session arriving after a long gap
restarts the streak rather than continuing it. Each one visibly helps, so recovery feels like
progress rather than a cliff. Finishing counts regardless of your score: the garden rewards turning
up, not being right.

None of this runs on a timer or a background job. The server stores two columns — when you last
finished a session, and the streak since the last long gap — and derives everything else from them,
so reading the garden never writes to it and nothing decays while the app is closed.

#### Streak chests

The second reward is for **coming back every day**:
- **A day counts** when you finish one practice **without a mistake**, or **three at 50% or
  better**. Practices shorter than 5 questions don't count.
- **The day's fifth flash card completes the day too**, however the cards were rated.
- **Seven days in a row earn a chest**, and so does every further seven.
- **The day is your own.** Each practice carries the device's offset from UTC, so 23:30 in
  Prague counts for Prague's date, offline too.

**Opening a chest:**
- One item drops onto **Your items**, a shelf above the shop, and one **kanji card** into the card
  collection (see *Chests and cards* below). Rarer items drop less often:

  | Rarity | Chance |
  | --- | --- |
  | Common (grey) | 60% |
  | Rare (blue) | 27% |
  | Epic (purple) | 10% |
  | Legendary (gold) | 3% |

- Each item's `rarity` and the `drop_rates` sit in `data/plants.json`, next to the prices. The
  rates are weights, so they need not add up to 1.
- **The rarity's colour** shows only as a glow around the item as it comes out of the chest. On the
  shelf and in the scene it looks like any other item.
- **Placing a won item is free.** Taking it out of the scene puts it back on the shelf instead of
  refunding bamboo. Every item can still be bought in the shop as before.
- **Opening needs a connection**, because the draw happens on the server. The streak itself counts
  queued practice straight away, and a chest arrives with the sync that completes the week.

#### Chests and cards

**Kinds of chest** are a list in `data/chests.json`. Each says what it drops (`items`, `cards`)
and how it is had:

| Chest | How | Drops |
| --- | --- | --- |
| Streak chest | earned by a 7-day streak (`"earned": true`) | 3 garden items + 10 cards |
| Garden chest | bought for 1000 bamboo (`"cost"`) | 1 garden item |
| Card chest | **given for every finished practice** with at least 50% right (`"for_practice"`), or bought for 100 bamboo | 5 cards |

- A chest may set its own `drop_rates`; otherwise it uses `plants.json`'s.
- **A new chest is a new entry** in the file. The garden page and the collection page list
  whatever is there, so nothing else needs to change.
- A bought chest is paid for and opened at once, on the server.

**The practice chest.** `"for_practice": {"min_ratio": 0.5}` gives one of that chest for every
finished practice that counts:
- **What counts:** at least `KANTANJI_STREAK_MIN_QUESTIONS` questions (5), the same minimum as the
  streak, and at least `min_ratio` of the points. `true` instead of an object means any score.
  Homework attempts are practice and count; teacher tests do not.
- **Why a minimum score:** without one, tapping through five questions at random would give a chest
  worth 100 bamboo in seconds, which would make bamboo pointless for buying cards.
- **Flash cards** give one a day, with the fifth card.
- **Given when the practice syncs**, by the server, which grades it again. Each one is a row in
  `owned_chests` (per user and kind of chest) and waits there until it is opened. A replayed sync
  answers from its receipt, so a practice is never paid twice.
- **The device says so straight away:** the results show "This practice earned you a chest", or what
  it would have taken to earn one. Offline it says the chest comes once the practice syncs, and the
  collection shows it as *coming*. The rule is ported (`earnsPracticeChest`) and checked against
  `data/streak-fixtures.json` on both sides.
- **Opening it** happens on the garden page or in the collection: **Open (n)** next to the chest.
  Like every chest, that needs a connection.
- At most one chest is given for practice. It needs no `cost`; without one it cannot be bought.

**Cards.** Every kanji the KanjiBase courses teach is a card (`kanji:一`).
- **Any copy can be of any rarity.** A card's rarity is rolled with the chest's odds. The kanji is
  one you have learned (memory step 1): one you have no card of yet while there is one, else another
  copy of one you have. Only someone who has learned nothing gets any kanji of the pool.
  `KANTANJI_CARD_LEARNED_BIAS` (default 1) is the share of cards that follow this rule.
- **Combining:** 3 copies of a card at one rarity make 1 copy at the next (common → rare → epic →
  legendary). The 3 is `KANTANJI_CARD_COMBINE_COUNT`.
- **A card shows how well you know its kanji**, by itself or through any word written with it: the
  memory steps of `src/lib/memory.ts` (`app/services/memory_levels.py` on the server, both held to
  `data/memory-fixtures.json`). From step 1 the card has a red seal that fills in; at the top step
  (known for good) it turns gold, shows its readings, and **combines with one copy fewer** (never
  fewer than two). The collection has a *Learned* filter.
- **Sets:** the kanji one lesson of a course teaches are a set, shown as a group with its progress
  and three stamps. Each tier pays once (`card_set_rewards`): **gathered** (every card) and
  **polished** (every card rare or rarer) give unopened chests, **mastered** (every kanji known for
  good, cards or not) marks the set for good. What each tier pays is `data/card-sets.json`.
- **The wanted card:** each local day wants one card you had none of when the day began, preferably
  a kanji you have practised. 5 right answers that day on words with it (`KANTANJI_WANTED_CARD_ANSWERS`)
  earn it, rare, claimed with the cards from practice. It is gone with the day; nothing carries over.
  It is shown in the collection and on the Today card.
- **Karuta** (from the collection, needs a connection): some of your cards of kanji you have
  practised (memory step 1; the server checks it too) lie on the table, a meaning or the readings of
  one is called, and you take it. A wrong card only shakes; the call
  waits. A round is 10 different cards (`KANTANJI_KARUTA_CALLS`) and pays the same however it went,
  20 bamboo plus 2 for each card whose kanji you know for good, for 5 rounds a day
  (`KANTANJI_KARUTA_*`); a retried round (`round_id`) is paid once. The game is
  `src/lib/karuta.ts` (`npm run check:karuta`), the payout `app/services/karuta.py`. Karuta answers
  are not recorded as practice: they feed neither the schedule nor the statistics.
- **Cards from practice:** every 10 right answers on words written with a kanji earn a **common
  card of that kanji**, claimed with **Claim cards from practice** in the collection. The claimed
  cards are then shown as a chest's last window shows what came out, and added.
  - **What counts:** an exercise answered with full credit, on its own or as homework. Half a point
    does not, and neither does a test's question. Each kanji of the word counts once: 学生 right is
    one for 学 and one for 生. Only kanji that are cards count.
  - **Counted from the statistics** (`answer_events`) whenever the collection is asked for, so
    nothing is decided on the device: practice done offline earns its cards once it syncs, and
    past practice counts too. `practice_card_claims` remembers how many of each kanji's cards were
    already claimed, so each is claimed once.
  - The 10 is `KANTANJI_PRACTICE_CARD_ANSWERS`. The rule is in `app/services/practice_cards.py`.
- **Card collection** (in the menu) shows:
  - every card, with the ones you have in the colour of your rarest copy and the rest as
    outlines;
  - search, a filter for collected, missing and combinable cards, the card chests waiting to be
    opened and for sale, and the cards from practice waiting to be claimed;
  - for each card, its readings and meaning, the copies per rarity, and a Combine button.
- **Each rarity can have its own font** for the card's kanji, set in
  `frontend/src/config/cardFonts.ts`: put the font file in `frontend/assets/fonts/` and point the
  rarity at it. Now: common the app's usual font (plain, easy to read), rare Naganoshi, epic
  mofuji04, legendary ShokakiSarariGyotai (a semi-cursive brush font). A rarity with no font, a card not collected yet, and a card whose font has not loaded yet use the
  app's usual font. Each font loads the first time a card of its rarity is drawn (or a chest is
  about to be opened), not at start-up.
- **Offline**, the collection shows the copy kept on the device, with when it was saved; search and
  the filters work. Every sync re-checks it by `ETag`, so it is current without opening the page
  first. Combining, opening chests and claiming cards from practice wait for a connection.
- **A kanji that leaves every course** stops dropping, but copies already collected stay.

**Adding a kind of card** (KanjiBase's words, say):
1. Write a source next to `KanjiBaseCards` in `app/services/cards.py`, with `kind`, `pool()` and
   `describe()`.
2. Add it to `card_sources()`. Its cards are `<kind>:<key>`, so no table changes.

#### The artwork

The artwork is **vector, drawn in code** (`src/components/art/`, using `react-native-svg`), not image
files. That means one drawing serves a 28 px board tile and a 44 px shop card with nothing to
re-export, it scales to any screen, and it adds ~85 KB to the bundle instead of a folder of PNGs.
The garden keeps its own natural palette rather than following the app's colour theme — recolouring
soil and vermilion paint to match an indigo UI accent would look wrong.

To see the whole set at once while tweaking it:

```bash
cd frontend
npm run art:preview        # writes art-preview.svg — open it in a browser
```

That renders the real components through `react-dom/server`, so the preview cannot drift from what
the app draws.

---

## Quick start (Docker — recommended)

```bash
docker compose --profile app up --build
```

(Set `COMPOSE_PROFILES=app` in your shell to drop the flag.) Then open **http://localhost:3000**. The backend waits for Postgres, runs both parts' migrations,
seeds the garden catalogue and the demo accounts, and starts serving.

**The library starts empty**: it comes from KanjiBase. On a fresh development stack, give
KanjiBase an admin on first start and load the sample course:

```bash
KANJIBASE_ADMIN_PASSWORD=<something long> docker compose --profile app up -d --build
cd backend && python dev_seed_kanjibase.py --password <that password>
docker compose --profile app exec backend python -m app.cli sync-library   # or wait for the poll
```

| Service  | URL                        | Notes                                   |
| -------- | -------------------------- | --------------------------------------- |
| Web app  | http://localhost:3000      | nginx serving the static Expo web build |
| API      | http://localhost:8000      | FastAPI, this machine only (see below)  |
| API docs | http://localhost:8000/docs | Swagger UI, with a JWT "Authorize" box  |
| Postgres | localhost:5432             | `kantanji` / `kantanji` / db `kantanji` |

nginx proxies `/api/` to the backend container, so the browser talks to a single origin and no CORS
configuration is needed. The backend's own port is published on `127.0.0.1` only: from another
device (a phone on the LAN) use nginx on `:3000`, which serves the same API under `/api/`. nginx is
also the one proxy whose `X-Forwarded-For` the backend believes (`KANTANJI_TRUSTED_PROXIES`, set to
`127.0.0.1,::1,frontend` in compose), so per-address limits count the real client.

**Developing with live reload.** With `docker-compose.dev.yml` on top, saved changes reach the
running containers without a rebuild:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile app up --build --watch
```

Open **http://localhost:8081** (not :3000, which this does not serve): a frontend change shows in
place, a Python change restarts the server, a new migration restarts the container and runs, and a
changed `requirements.txt` or `package-lock.json` rebuilds the image. Keep the command running; it is
what watches the files. Installing the web app and opening it offline need the real build on :3000,
and KanjiBase's own web UI is not reloaded: run `npm run dev` in `kanjibase/web` for that.

The same backend also runs the **KanjiBase data server** (the kanji/vocabulary database that
replaces the old KanTanJi sheets generator) at **http://localhost:8000/db/** (also proxied at
http://localhost:3000/db/). For the data server alone use `docker compose --profile data up --build`.
Underneath, the profiles set these switches on the server container:

| Variable | Default | Effect |
| -------- | ------- | ------ |
| `KANTANJI_SERVE_APP` | `true` | mobile app API at `/api/v1` |
| `KANTANJI_SERVE_DATA` | `true` | data server at `KANTANJI_DATA_ROOT` |
| `KANTANJI_DATA_ROOT` | `/db` | mount point of the data server (API `/db/api/v1`) |

Details in [kanjibase/README.md](kanjibase/README.md).

One account per role is seeded, so every feature is reachable on a fresh database:

| Account | Password | Role |
| ------- | -------- | ---- |
| `demo` | `demo1234` | student |
| `teacher` | `teacher1234` | teacher — classes, tests, homework |
| `admin` | `admin1234` | administrator — everything a teacher can do, plus publishing to the shared library |

*Continue as guest* also works, with no saved progress. The admin is seeded by the installer rather
than left to `python -m app.cli set-role`, because otherwise the admin-only features cannot be tried
at all without reading the docs first — registration still refuses to grant admin to anyone asking
for it. **Change these passwords before exposing the app beyond localhost.**

Stop with `Ctrl+C`, or `docker compose --profile "*" down` (without a profile, `down` leaves the
profiled services running). Data survives restarts in the `kantanji-pgdata` volume; add `-v` to start
from scratch.

---

## Running without Docker (development)

Requires **Python 3.11+**, **Node 22.13+** and a PostgreSQL you can reach.

### 1. Database

```bash
docker run -d --name kantanji-pg -p 5432:5432 \
  -e POSTGRES_USER=kantanji -e POSTGRES_PASSWORD=kantanji -e POSTGRES_DB=kantanji \
  postgres:17-alpine
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

alembic upgrade head              # create the schema
python -m app.cli seed            # the garden catalogue and demo accounts (also done on start-up)
uvicorn app.main:app --reload --port 8000
```

`app.main:app` is the mobile API alone. To run it together with the data server use
`uvicorn server:app` (after `alembic -n kanjibase upgrade head`); see
[kanjibase/README.md](kanjibase/README.md).

Check it: http://localhost:8000/docs

### 3. Frontend

```bash
cd frontend
npm install
npm run web        # browser at http://localhost:8081
```

The frontend figures out where the API lives on its own:

| Where it runs                 | API base URL it uses                    |
| ----------------------------- | --------------------------------------- |
| `npm run web` (port 8081)     | `http://localhost:8000`                 |
| Served by nginx (Docker)      | same origin, proxied to the backend     |
| Expo Go / a dev build on LAN  | `http://<your-dev-machine-LAN-IP>:8000` |
| **A release build**           | **nothing — you must set it** (below)   |

Override it with `EXPO_PUBLIC_API_URL=http://host:8000 npm run web`.

### Running on a phone with Expo Go

```bash
cd frontend
npm start          # scan the QR code with Expo Go
```

The LAN IP is taken from the Metro bundler URL, so no hard-coded address is needed — just run the
backend with `--host 0.0.0.0` and allow port 8000 through your firewall.

### Building a real Android app

Expo Go fetches the JS bundle from the Metro dev server, so **offline mode cannot be demonstrated
there** — you need a build with the bundle embedded. The local database is `expo-sqlite`, a native
module, so a build made before it was added must be rebuilt (`npx expo prebuild -p android` picks
up its config plugin first).

```bash
cd frontend
npx expo run:android --variant release
```

Prerequisites, and the traps in order:

**Node and the Android SDK must be on the same machine.** On Windows with WSL this is the usual
first failure: Android Studio installs the SDK on the Windows side, so building from WSL fails with
`Failed to resolve the Android SDK path` and then `spawn adb EACCES`. Build from PowerShell, and
make sure `npm ci` was also run from Windows — a `node_modules` installed under Linux has no `.cmd`
shims for `node_modules/.bin`.

```powershell
setx ANDROID_HOME "$env:LOCALAPPDATA\Android\Sdk"
setx JAVA_HOME    "C:\Program Files\Java\jdk-21"   # not Android Studio's jbr: see below
# then, in a new shell:
$env:PATH = "$env:ANDROID_HOME\platform-tools;$env:ANDROID_HOME\emulator;$env:PATH"
```

**Build with JDK 21, not the JDK Android Studio bundles.** Recent Android Studio ships JetBrains
Runtime 25, and React Native's CMake step fails under it with a `restricted method` error. Install
a JDK 21 and point `JAVA_HOME` at it. Never run two Gradle builds at once on the same project —
they share `android/build` and corrupt each other (`gradlew --stop` and delete the build
folders to recover).

**A release build must be told where the backend is.** On native, `src/config/env.ts` derives the
API host from the Metro bundle URL — and a release build has no Metro, so it falls back to
`localhost:8000`, which on a phone means the phone itself. Pass it at build time:

```powershell
$env:EXPO_PUBLIC_API_URL = "http://10.0.2.2:3000"   # emulator: 10.0.2.2 is the host
$env:EXPO_PUBLIC_API_URL = "http://192.168.1.x:3000" # physical device: your LAN IP
```

With the Docker stack use port **3000** (nginx, which proxies `/api/`): the backend's own port 8000
is published on this machine only. A backend run without Docker (`uvicorn … --port 8000`) is
reached on 8000 directly.

**Cleartext HTTP is blocked in release builds** on Android 9+, and the generated manifest only
allows it for debug. `app.json` therefore carries `expo-build-properties` with
`android.usesCleartextTraffic: true` — without it the release app cannot reach an `http://` backend
at all. It is a config plugin rather than a manifest edit because `prebuild` regenerates the
manifest.

**The C++ build relies on CMake shortening long paths.** Expo SDK 58 sets
`CMAKE_OBJECT_PATH_MAX=1024` for every native module, which stops CMake from shortening long object
file paths. From a checkout under `C:\Users\<name>\Documents\…` the deepest come to about 266
characters, past Windows' 260, and the build stops with `ninja: error: mkdir(…): No such file or
directory`. `plugins/withCmakeObjectPathMax.js`, listed in `app.json`, writes
`expo.android.cmakeObjectPathMax=0` into the generated `android/gradle.properties`, which keeps
CMake's defaults and so its shortening. Turning on long paths in Windows would not be enough on
its own: the CMake 3.22 the Android build uses comes with a Ninja that cannot use them.

**Release builds are shrunk by R8** since SDK 58 (`android.enableMinifyInReleaseBuilds=true` in
the generated `gradle.properties`). If a native library breaks only in a release build, suspect
that first; `enableMinifyInReleaseBuilds: false` under `android` in the `expo-build-properties`
options turns it off. The first build after an SDK upgrade also downloads the new Gradle and
Android build tools, so it takes noticeably longer.

**Text from other apps.** On Android, `modules/add-word` is a local Expo module with one activity in
the selection and share menus; it opens the app with `kantanji://addWord?text=…`. Being a module, it
is linked by every `prebuild`. On iOS, the `expo-sharing` plugin in `app.json` adds a share
extension. Receiving shares is **experimental** in Expo, and the extension needs an App Group
(`group.com.kantanji.app`), so signing with an Apple developer account. **The iOS side has not been
built or tried yet.** To try the Android side without another app:

```bash
adb shell am start -a android.intent.action.PROCESS_TEXT -t text/plain --es android.intent.extra.PROCESS_TEXT 学校
```

`android/` and `ios/` are generated by `expo prebuild` and are **gitignored**. After changing
`app.json` plugins, regenerate them (`npx expo prebuild --clean -p android`) — `expo run:android`
only prebuilds when the directory is missing.

---

## Database

### Schema

```
users ──< decks ──< deck_kanji >── kanji
                        │
                        └──< vocab_items

decks ──< deck_sources >── decks                 a custom deck's sources (library / personal only)
decks ──< deck_selected_entries >── deck_kanji   custom-deck selections: whole sections…
decks ──< deck_selected_vocab >── vocab_items    …and single words
decks ──< deck_lessons                           a deck's lessons: a course's, a personal deck's, a custom deck's own
decks ──< deck_lesson_kanji >── kanji            a custom deck's kanji, each in one of its lessons…
decks ──< deck_lesson_vocab >── vocab_items      …and its words without kanji

users ──1 gardens ──< garden_items >── plants
             └──< garden_inventory >── plants      (items on the shelf)
users ──< practice_days                            (streak, per local day)
users ──< user_preferences                         (what the account chose, per key: class, filters)
users ──< imported_reviews                         (reviews from Anki, which only the schedule counts)
users ──< word_proposals >── vocab_items           (words suggested to KanjiBase, until they are settled)
users ──< favourite_items                          (starred words and kanji, named as answers name them)
users ──< answer_events                            (every graded answer, for the statistics and the schedule)
users ──< item_schedules                           (what they know, per item and skill)
users ──< chest_drops >── plants                   (what each chest gave)

users ──< classrooms ──< classroom_members >── users
              │  ▲
              │  └──< test_classrooms >── tests       (a test set for several classes)
              │  ▲
              │  └──< deck_classrooms >── decks       (a deck shared with several classes)
              │  ▲
              │  └──< class_units ──< class_unit_items >── decks, assignments, tests   (its curriculum)
              └──< assignment_classrooms >── assignments   (homework for several classes)
                        assignments ──< assignment_submissions >── users
                        └── tests ──< test_questions ──< test_options
```

`kanji` is global — one row per character with its readings and meaning, which are KanjiBase's:
only the library sync writes them. Vocabulary hangs off the **deck/kanji pair** rather than off the
kanji, because a different deck may teach the same kanji with different words. A personal deck may
give a kanji its own readings and meaning on that pair (`deck_kanji.kunyomi`, `onyomi`, `meanings`);
left empty, the shared ones show. A `deck_kanji` with no kanji is the deck's **kana section**.

A deck is one of three kinds:

| Kind | Owns rows | Visible to | Created by |
| ---- | --------- | ---------- | ---------- |
| `library` | yes | everyone | the KanjiBase sync, one deck per published course |
| `personal` | yes | its owner | `POST /decks/import` |
| `custom` | no — references one or more library / personal decks | its owner | the deck builder |

The deck list tells the client what it may do with each one — `is_owner`, `can_edit`
(a custom selection *and* yours) and `can_be_source` (owns its own rows). Re-deriving those
from `is_custom` is what once put an Edit button on a deck a teacher had shared with the class.

Deck ids in URLs are `kb-<course id>` for library decks (stable across every sync) and the
**UUID** for personal and custom ones.

### Migrations

```bash
cd backend
alembic upgrade head                              # apply
alembic revision --autogenerate -m "what changed" # after editing app/db/models.py
alembic check                                     # fail if models and schema drift apart
alembic downgrade base                            # tear down
```

`alembic/env.py` takes the URL from app settings, so credentials never live in a checked-in file.

---

## JSON import / export

A deck's JSON is the *interchange format*, not the store: an export writes it and an import reads it
back. (`data/` no longer holds decks; the library comes from KanjiBase.) Because the original `tango`
markup is stored verbatim, export is lossless — exporting and re-importing reproduces the same rows.

### CLI

```bash
cd backend
python -m app.cli sync-library [--force]  # update the library from KanjiBase now
python -m app.cli seed                    # the garden catalogue and the demo accounts
python -m app.cli export <deck> -o out.json
python -m app.cli decks [--json]          # list what is in the database
python -m app.cli users                   # list accounts and roles
python -m app.cli set-role <user> admin   # the only way to make an administrator
python -m app.cli rebuild-schedule        # work out everybody's schedule from their answers again
python -m app.cli seed-stats              # a demo class with six weeks of practice (development)
python -m app.cli seed-learners           # demo learners at each point of a guided class (development)
python -m app.cli seed-word-labels        # the sample course's word labels into KanjiBase (development)
python -m app.cli seed-word-tags          # tags for KanjiBase, borrowed from kantanji.eu (development)
```

### API (manages your own decks)

```
POST /api/v1/decks/import        -> creates a deck of your own
GET  /api/v1/decks/{id}/export   -> the same JSON format personal imports use
```

An API import is always **personal**: visible only to you, with a UUID, so it can never collide
with or overwrite a library deck. `"as_library": true` is refused with 403 for everyone, because
the library comes only from KanjiBase.

To grant yourself an admin account (there is no self-service route — registration rejects
`role: "admin"` outright):

```bash
docker exec kantanji-backend-1 python -m app.cli set-role <username> admin
```

### Deck format

```json
[
  {
    "kanji": "一",
    "kunyomi": "ひと・つ, ひと～",
    "onyomi": "イチ",
    "imi": "jedna",
    "vocab": [
      { "tango": "一<いち>年<ねん>生<せい>", "imi": "student prvního ročníku, prvák" },
      { "tango": "＜一日＞＜ついたち＞", "imi": "prvního (v měsíci)" }
    ]
  },
  { "kanji": "", "vocab": [{ "tango": "あっさり", "imi": "lehce" }] }
]
```

A kanji's `imi` (or `meanings`, per language) is optional, and so are a word's `labels` (or `tags`)
and `meanings` (`{"cs": ..., "en": ...}`, beside its `imi`). An empty `kanji` (or `かな`, as KanjiBase
names its block of kana words) is the kana section.

**Lessons** are optional too: a kanji's `"lesson": "Lekce 1"` puts it in that lesson, and a word
without kanji takes a `lesson` of its own. Lessons are made in the order they first appear, and an
export writes them back by name.

`tango` carries furigana in two notations, both supported (and both half- and full-width brackets):
base characters followed by their reading, or an explicit kanji group followed by its reading.
`app/services/furigana.py` turns that into ruby segments; on the device `surfaceOfTango` /
`readingOfTango` (`lib/words.ts`) read the same markup, full-width brackets included.

---

## API

All endpoints live under `/api/v1`. Authentication is `Authorization: Bearer <JWT>`.

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/health` | | Health check, including the database |
| POST | `/auth/register` | | Create an account, returns a JWT |
| POST | `/auth/login` | | Sign in, returns a JWT |
| GET | `/auth/me` | ✔ | Current user |
| PATCH | `/auth/me` | ✔ | Change your display name — the username is fixed |
| DELETE | `/auth/me` | ✔ | Delete your account and everything it owns, confirmed with `{password}`; the last admin cannot |
| POST | `/auth/password` | ✔ | Change your password, proving the current one |
| GET | `/decks` | opt. | Library decks, plus your own when signed in |
| GET | `/decks/{id}` | opt. | Full deck, parsed. Sends an `ETag`; answers `If-None-Match` with `304` |
| GET | `/decks/{id}/export` | opt. | Deck as an importable JSON document |
| POST | `/decks/import/csv` | ✔ | Read a sheet into the JSON document, without saving it (the preview does this too) |
| POST | `/decks/import/preview` | ✔ | Read a JSON or CSV file without saving it, and match its kanji against the library (KanjiBase) |
| POST | `/decks/library/lookup` | ✔ | What KanjiBase has for kanji typed into an editor (`{kanji, words}`): readings, meaning, its words the deck lacks |
| POST | `/decks/import` | ✔ | Import a JSON document as a deck of your own, with `kanjibase` choices of what to take from the library (`as_library` is refused) |
| POST | `/decks/custom` | ✔ | Build a deck from selected kanji / words of one or more decks (`sources`), optionally in `lessons` of its own |
| GET | `/decks/custom/{id}` | ✔ | The stored selections per source and its own lessons, for re-editing |
| PATCH | `/decks/custom/{id}` | ✔ | Rename, or replace the sources and selections, or its `lessons` (matched by key, so a lesson keeps its key) |
| GET | `/decks/{id}/editor` | ✔ | One of your imported decks, as the deck editor edits it (word ids, what follows KanjiBase, KanjiBase matches) |
| PUT | `/decks/{id}/content` | ✔ | Save the deck editor's document and `lessons` over the deck, in place: words and lessons keep their ids |
| POST | `/decks/merge` | ✔ | Your own imported decks into the first of `deck_ids`; their lessons stay, each deck becomes one, or none (`parts`). A word several have is kept once, with what is known about each |
| POST | `/decks/words/move` | ✔ | Move or copy words of one of your imported decks to another or a new one. Moved words keep their ids |
| GET | `/decks/{id}/kanjibase` | ✔ | One of your imported decks beside KanjiBase's: the decks of an order that have its words, the words they lack, and what differs |
| POST | `/decks/{id}/kanjibase` | ✔ | Give that deck up for KanjiBase's. `move`, `link` and `drop` have to name every word the order lacks |
| GET | `/decks/{id}/usage` | ✔ | What uses one of your decks (classes, decks built from it, homework, answers): asked before deleting it |
| DELETE | `/decks/{id}` | ✔ | Delete a deck you own |
| GET | `/quiz/modes` | | Exercise types and their answer format |
| POST | `/quiz/sessions` | opt. | Start a quiz (signed in ⇒ earns bamboo) |
| GET | `/quiz/sessions/{id}` | | A session as it stands, without the answer key |
| POST | `/quiz/sessions/{id}/answers` | | Submit one answer, get feedback + reward |
| GET | `/garden` | ✔ | Bamboo balance, ground, placed items, and how the garden is doing |
| GET | `/garden/shop` | ✔ | The catalogue, and the `rules` (prices, refunds, the care clock) a device needs to run the garden offline |
| POST | `/garden/items` | ✔ | Buy something and drop it at `{x, y}` (scene fractions, 0–1) |
| PATCH | `/garden/items/{id}` | ✔ | Move, resize or restack — rearranging is free |
| DELETE | `/garden/items/{id}` | ✔ | Remove one, refunding half the price |
| DELETE | `/garden/items` | ✔ | Empty the scene, refunding everything |
| GET | `/garden/chests` | ✔ | The kinds of chest (`data/chests.json`): what each drops and costs, which one practice gives, and how many of each are waiting (`owned`) |
| POST | `/garden/chests/open` | ✔ | Open an earned streak chest: items onto the shelf and cards into the collection |
| POST | `/garden/chests/{id}/open` | ✔ | Open a chest of one kind: `?owned=true` opens one you were given (for practice), otherwise it is bought for its cost in bamboo |
| GET | `/cards` | ✔ | The card collection: every card to collect, with your copies per rarity, and how many cards practice has earned and not claimed (`practice_waiting`). Sends an `ETag`; answers `If-None-Match` with `304` |
| POST | `/cards/combine` | ✔ | Combine `{card_id, rarity}`: 3 copies (`KANTANJI_CARD_COMBINE_COUNT`) into one of the next rarity |
| POST | `/cards/practice/claim` | ✔ | Add every card practice has earned and not claimed yet (a common card of a kanji per 10 right answers on its words); answers with what was added |
| PUT | `/garden/ground` | ✔ | Choose dirt / grass / moss / sand |
| POST | `/analyze` | | Furigana for arbitrary text |
| GET | `/classrooms` | ✔ | Classes you teach, or have joined |
| POST | `/classrooms` | teacher | Create a class |
| POST | `/classrooms/join` | ✔ | Join with a code |
| GET | `/classrooms/{id}` | ✔ | One class, with its members and join code for its teacher only |
| PATCH | `/classrooms/{id}` | teacher | Rename, archive, or reissue the join code |
| DELETE | `/classrooms/{id}` | teacher | Delete the class, and homework set for it alone, with its results |
| DELETE | `/classrooms/{id}/leave` | ✔ | Leave a class |
| DELETE | `/classrooms/{id}/members/{uid}` | teacher | Remove a student |
| GET | `/classrooms/{id}/curriculum` | ✔ | Its units in order; a student gets only the title and date of a closed one |
| POST | `/classrooms/{id}/units` | teacher | Add a unit. Like every change below, answers with the whole curriculum |
| PUT | `/classrooms/{id}/units/{unit}` | teacher | Replace a unit and what is in it |
| DELETE | `/classrooms/{id}/units/{unit}?work=` | teacher | Delete a unit; `work` is `keep` or `delete`, needed when it holds homework or tests |
| PUT | `/classrooms/{id}/units/order` | teacher | Reorder the units |
| POST | `/classrooms/{id}/units/open` | teacher | Open all of them now |
| POST | `/classrooms/{id}/units/build` | teacher | Add units made from a deck's lessons |
| POST | `/classrooms/{id}/units/{unit}/move` | teacher | Move it and the later closed ones by some days |
| POST | `/classrooms/{id}/copy/preview` | teacher | The dates a copy of the class would have (`mode`, `start`, `end`, `time_zone`); nothing is written |
| POST | `/classrooms/{id}/copy` | teacher | Make the copy, on the dates given |
| PUT/DELETE | `/classrooms/{id}/decks/{deck}` | teacher | Share / unshare one of your decks |
| GET/POST | `/tests` | teacher | List or write tests |
| POST | `/tests/answer-preview` | teacher | For the test editor: the kana form a typed question accepts, any pattern that cannot be used, and what a sample answer would score |
| GET | `/tests/{id}` | ✔ | The paper (answer key withheld from students) |
| PATCH/DELETE | `/tests/{id}` | teacher | Edit or delete |
| GET | `/tests/{id}/attempts?student_id=` | teacher | Every time one student sat it, newest first |
| GET | `/tests/available` | ✔ | Tests set for your classes, answer keys stripped |
| POST | `/tests/{id}/attempts` | ✔ | Sit a test directly, once it has opened |
| POST | `/quiz/sessions/{id}/submit` | opt. | Hand in a whole test paper; marks it once |
| GET | `/assignments` | ✔ | Your homework, or your classes' progress |
| POST | `/assignments` | teacher | Set homework for the classes in `classroom_ids` |
| POST | `/classrooms/{id}/assignments` | teacher | Set homework for that one class |
| GET | `/assignments/{id}` | ✔ | One piece of homework (with the class's results, for its teacher) |
| PATCH/DELETE | `/assignments/{id}` | teacher | Edit anything about it, or withdraw it |
| GET | `/assignments/{id}/attempts?student_id=` | teacher | Every attempt one student made, newest first |
| POST | `/assignments/{id}/attempts` | ✔ | Start an attempt at test homework (deck homework is played on the device) |
| POST | `/sync` | ✔ | Hand in what a device queued offline: finished practice and homework, garden changes, added words, preferences, stars. One result per operation; safe to resend |
| GET | `/words/lookup?q=` | ✔ | KanjiBase's words written, read or meaning this (exact ones first), and how a dictionary reads it. 503 when KanjiBase cannot be asked |
| POST | `/decks/import/anki/preview` | ✔ | What an Anki export holds and how much is recognised (multipart: `files`, and `choices` as JSON). Keeps nothing |
| POST | `/decks/import/anki` | ✔ | Take over its reviews, and make decks where `choices` say so |
| GET | `/words/pairings` | ✔ | Your words suggested to KanjiBase, what became of them, and whether this server suggests any |
| PATCH | `/words/{id}` | ✔ | Correct a word of your imported deck: `tango` with furigana, `meaning` in `language`. A changed text unlinks it from KanjiBase; another's word, or a library one, is 404 (KanjiBase words are corrected there) |
| POST | `/words/{id}/pair` | ✔ | Link a word of your imported deck to KanjiBase's (`kb_entity_id`), taking its text or keeping yours (`kb_choice`: `replace`, `keep`); without an id, leave it and stop asking |
| GET | `/preferences` | ✔ | What you chose in the app (class, filters), to take over on another device |
| GET | `/favourites` | ✔ | What you starred, and what you took the star off |
| GET | `/schedule` | ✔ | What you know, per item and skill. Has an `ETag`; says nothing about how much waits |
| GET | `/strokes?characters=` | | How up to 100 kanji are written |
| GET | `/strokes/licence` | | The licence of the stroke data |
| GET | `/stats/me?days=&deck_id=&classroom_id=` | ✔ | Your own statistics (`days`: 7, 30, 90, 365, or 0 for all time), for one deck or for what a class of yours studies. All three reports also take `lesson` (needs `deck_id`), `mode`, `skill`, `source` (`practice`, `homework`, `test`) and `tag`, repeatable (needs a deck; your own, or a class) |
| GET | `/stats/classrooms/{id}?days=&deck_id=` | teacher | A class you teach: every current member since they joined |
| GET | `/stats/classrooms/{id}/students/{uid}?days=&deck_id=` | teacher | One student of that class |
| GET | `/stats/tests/{id}` | teacher | A test of yours, question by question, with the common wrong answers |
| GET | `/admin/library` | admin | What the library follows, and the KanjiBase revision each library deck was synced from |
| POST | `/admin/library/sync?force=` | admin | Sync the library from KanjiBase now, instead of waiting for the next poll |
| GET | `/tokens` | ✔ | Your personal tokens for outside apps (never their keys) |
| POST | `/tokens` | ✔ | Make one (`{name, app, scopes, days, password}`); the key is in this reply only |
| DELETE | `/tokens/{id}` | ✔ | Revoke one |

Games and outside apps have their own API under `/api/ext/v1`, opened by a personal token or the
app's sign-in, with CORS open to any page and a rate limit per token: see `docs/ext-api.md`.

The answer key never ships with a question: choice questions hide which option is right, and reading
questions send neither the reading nor the furigana. Both are revealed only in the response to an
answer submission, which also carries the character-by-character diff.

### Tokens

Access tokens are HS256 JWTs carrying `sub`, `iss`, `aud`, `iat`, `nbf`, `exp`, `jti` and a `typ`
claim that distinguishes access tokens from any other token type added later. Verification requires
issuer, audience and expiry, so a token minted for another service — or with `alg: none` — is
rejected. Everything token-shaped goes through `backend/common/security.py`, shared with KanjiBase
(`app/core/security.py` re-exports it), so moving to RS256 with a key pair means changing that one
module.

---

## Project layout

```
KanTanJi/
├── data/                             # the garden catalogue, the chests, and shared test fixtures
│   ├── plants.json, chests.json
│   ├── *-fixtures.json               # grading, care, distractor, practice-payout, streak, tag-filter
│   ├── genki.csv
│   └── bamboo.png
├── kanjibase/                        # the KanjiBase data server's web UI and reference data
│   └── data/samples/elementary-1-80.json   # sample course, in KanjiBase's format
├── scripts/                          # build-images / push-images / phone (.sh and .cmd)
├── backend/
│   ├── alembic/                      # migrations
│   ├── common/                       # shared with KanjiBase: settings, database, password hashing, JWTs
│   ├── kanjibase/                    # the KanjiBase data server (Python package)
│   ├── server.py                     # the combined server: the app's API and/or KanjiBase
│   ├── app/
│   │   ├── main.py                   # app factory, lifespan (connect + seed)
│   │   ├── cli.py                    # seed, sync-library, export, decks, users, set-role, seed-*
│   │   ├── core/                     # settings; security re-exports common/security.py
│   │   ├── db/                       # engine, session, ORM models, seeding
│   │   ├── models/                   # domain models (no ORM above this line)
│   │   ├── schemas/                  # request/response DTOs
│   │   ├── repositories/             # all SQL lives here
│   │   ├── services/
│   │   │   ├── furigana.py           # parses the tango markup
│   │   │   ├── kana.py               # normalisation + the answer diff
│   │   │   ├── deck_io.py            # JSON import/export (deck_csv.py: the sheets)
│   │   │   ├── deck_catalog.py       # library / personal / custom decks
│   │   │   ├── library_sync.py       # the library from KanjiBase
│   │   │   ├── classroom_service.py  # classes, membership, deck sharing
│   │   │   ├── assessment_service.py # tests, homework, submissions
│   │   │   ├── quiz_service.py       # session lifecycle, scoring, rewards
│   │   │   ├── sync_service.py       # hands in what a device queued, re-grading it
│   │   │   ├── stats_service.py      # the statistics (stats_recorder.py stores each answer)
│   │   │   ├── schedule_service.py, fsrs.py   # when an item is worth seeing again
│   │   │   ├── garden_service.py     # shop, the free-form scene and the bamboo wallet
│   │   │   ├── chest_service.py, card_service.py   # chests and the card collection
│   │   │   └── text_analyzer.py      # the reader's furigana engine
│   │   ├── exercises/                # one module per exercise, registry.py, similarity.py (the wrong options)
│   │   └── api/v1/                   # one module per area: auth, decks, quiz, garden, cards, sync, stats, …
│   ├── smoke_test.py                 # end-to-end against a real database
│   ├── *_test.py                     # teaching, sync, stats, cards, library_sync (see Tests)
│   ├── live_check.py                 # end-to-end against a running deployment
│   └── Dockerfile
├── frontend/
│   ├── App.tsx
│   ├── public/                       # index.html, manifest.json, icons (the PWA shell)
│   ├── scripts/                      # the check:* scripts
│   └── src/
│       ├── api/                      # fetch client + one module per resource
│       ├── components/               # AppHeader, AppSidebar, ConfirmDialog, Button,
│       │   │                         # Ruby, KanaDiff, FuriganaToken, ...
│       │   ├── stats/                # the statistics' charts, grids and tables
│       │   └── art/                  # the garden drawings + the field texture
│       ├── context/                  # Auth, Network, Sync, Garden contexts
│       ├── exercises/                # one folder per exercise (logic, question), registry.ts, components.ts
│       ├── hooks/                    # useResponsive, useQuizSession, useDeckSelection, useSidebarSwipe
│       ├── lib/                      # romaji → kana, lessons, tags, meanings, the web file picker, the wording of a server's 422, …
│       ├── navigation/               # tiny dependency-free router + the menu
│       ├── i18n/                     # en.ts (source of truth), cs.ts, provider
│       ├── offline/                  # local store (SQLite / IndexedDB), outbox, sync engine,
│       │                             # and the on-device quiz, garden and reader engines
│       ├── screens/                  # Home, Login, Practise, Review, Quiz, Reader, DeckBuilder,
│       │                             # Deck, DeckEditor, DeckImport, AddWord, Garden, CardCollection, Stats,
│       │                             # Classes, HomeworkEditor, TestEditor, Settings
│       └── theme/                    # four themes × light/dark, provider
└── docker-compose.yml
```

Layering is strict: routes talk to services, services talk to repositories, and only repositories
issue SQL. **Routes and schemas never see an ORM object** — a few services do, because `DeckCatalog`
and `GardenService` mutate rows directly — so what actually keeps a lazy load out of a response is
the `selectinload` in the repository plus the conversion to a pydantic domain model on the way out.

---

## Configuration

Environment variables prefixed with `KANTANJI_`; see [backend/.env.example](backend/.env.example).

| Variable | Default | Meaning |
| -------- | ------- | ------- |
| `KANTANJI_DATABASE_URL` | `postgresql+asyncpg://kantanji:kantanji@localhost:5432/kantanji` | Must use the asyncpg driver |
| `KANTANJI_SECRET_KEY` | dev value | Signs the JWTs — **change before any non-local deployment** |
| `KANTANJI_ACCESS_TOKEN_TTL_SECONDS` | `604800` | Token lifetime |
| `KANTANJI_DATA_DIR` | the repo's `data/` | The garden catalogue (`plants.json`) and the chests (`chests.json`) |
| `KANTANJI_SEED_ON_STARTUP` | `true` | Seed the garden catalogue and the demo accounts when the app starts |
| `KANTANJI_SEED_DEMO_USER` | `true` | Whether that seeding creates the three demo accounts |
| `KANTANJI_GARDEN_STARTING_BAMBOO` | `500` | Bamboo a new account starts with |
| `KANTANJI_GARDEN_REFUND_RATIO` | `0.5` | Share of the price returned when an item is removed |
| `KANTANJI_BAMBOO_PER_POINT` | `10` | Reward rate |
| `KANTANJI_COMBO_TIERS` | `[[3, 1.5], [6, 2], [10, 3]]` | Right answers in a row → multiplier (JSON); `[]` for none |
| `KANTANJI_MISS_PENALTY` | `5` | Bamboo a wrong answer in practice costs; `0` for none |
| `KANTANJI_MISS_PENALTY_STEP` | `5` | How much more each further wrong answer in a row costs |
| `KANTANJI_MISS_PENALTY_MAX` | `15` | The most one wrong answer costs; equal to the penalty makes it flat |
| `KANTANJI_CARD_BAMBOO` | `5` | Bamboo for one flash card, whatever the rating |
| `KANTANJI_CARDS_PAID_PER_DAY` | `20` | Flash cards of a day that are paid |
| `KANTANJI_GAME_BAMBOO_PER_DAY` | `150` | Bamboo all games together may pay in a UTC day |
| `KANTANJI_GAME_SESSION_MINUTES` | `120` | How long a game session on the external API lasts |
| `KANTANJI_EXT_REQUESTS_PER_MINUTE` | `240` | External API requests per token (or account) a minute, counted in process |
| `KANTANJI_TRUSTED_PROXIES` | `127.0.0.0/8,::1/128` | Proxies whose `X-Forwarded-For` is believed: addresses, CIDR blocks or host names (compose: `127.0.0.1,::1,frontend`). Never a whole private range |
| `KANTANJI_GARDEN_MAX_ITEMS` | `120` | Items one garden scene may hold (there is no grid) |
| `KANTANJI_GARDEN_IDLE_HOURS` | `48` | Hours without a finished practice before the garden starts to suffer |
| `KANTANJI_GARDEN_RECOVERY_SESSIONS` | `3` | Finished practices that bring a neglected garden back |
| `KANTANJI_STREAK_DAYS` | `7` | Days in a row that earn a streak chest |
| `KANTANJI_QUIZ_SESSION_DAYS` | `7` | How long a quiz or a test that was started can still be finished |
| `KANTANJI_STREAK_PERFECT_SESSIONS` | `1` | A day counts after this many practices without a mistake… |
| `KANTANJI_STREAK_HALF_SESSIONS` / `_HALF_RATIO` | `3` / `0.5` | …or after this many at this share of the points or better |
| `KANTANJI_STREAK_MIN_QUESTIONS` | `5` | Shorter practices count for neither the streak nor the practice chest |
| `KANTANJI_CARD_COMBINE_COUNT` | `3` | Copies of a card at one rarity that combine into one of the next |
| `KANTANJI_PRACTICE_CARD_ANSWERS` | `10` | Right answers on words with a kanji (practice and homework, not tests) that earn one common card of it |
| `KANTANJI_MAX_ANALYZE_LENGTH` | `5000` | Reader input limit |
| `KANTANJI_LIBRARY_SYNC_ENABLED` | `true` | The background library sync (off only in the test suites, which sync themselves) |
| `KANTANJI_KANJIBASE_URL` | `http://localhost:8000/db/api/v1` | KanjiBase's API; the default is the same server |
| `KANTANJI_KANJIBASE_FOLLOW` | `latest` | What the library follows: `latest`, every merged change, or `release`, only tagged releases |
| `KANTANJI_KANJIBASE_POLL_SECONDS` | `900` | How often to look for new merges (or a new release) |
| `KANTANJI_KANJIBASE_REQUIRE_RELEASE` | `true` | With `FOLLOW=release`: only sync tagged releases (`false`: latest data while nothing is released) |
| `KANTANJI_LIBRARY_PRIMARY_LANGUAGE` | `cs` | Which meaning fills the single `imi` field (empty when a word has none in it) |
| `KANTANJI_KANJIBASE_USERNAME` / `_PASSWORD` | empty | KanTanJi's own account in KanjiBase, for suggesting learners' words; without it none are suggested |
| `KANTANJI_WORD_PROPOSALS_PER_DAY` | `20` | Words of one learner suggested in a day |
| `KANTANJI_ANKI_MAX_BYTES` / `_MAX_UNPACKED_BYTES` | 100 MB / 200 MB | The largest Anki export, and its collection unpacked. `frontend/nginx.conf` has the first one too |

**The account for suggesting words** is an ordinary KanjiBase contributor. Its name is what reviewers
see as the author, so call it that; Docker Compose takes both settings from the shell or `.env`:

```bash
python -m kanjibase.cli create-user "KanTanJi learner" --role contributor
```

KanjiBase lets a contributor have 50 proposals under review (`KANJIBASE_CONTRIBUTOR_OPEN_PROPOSALS`).
Words beyond that wait in KanTanJi until some are reviewed; raise it if learners suggest many.

---

## Extending the app

- **New deck** — create the course in KanjiBase and merge it; the next sync brings it in (with
  `KANTANJI_KANJIBASE_FOLLOW=release`, release it too).
- **New plant or animal** — add an entry to `data/plants.json` and reseed, then draw it in
  `frontend/src/components/art/` and register it in `art/index.tsx`. Add the drawing's bounds to
  `art/bounds.ts` too (measured with `getBBox()` in a browser), or it is touched by its whole
  square. Or give it a PNG picture instead of a drawing: `frontend/assets/garden/<id>.png`, then
  `npm run garden:images` (see `frontend/assets/garden/README.md`). The art is optional: an item with
  none falls back to the emoji the API already sends.
- **New exercise type** — one module on each side and a line in each registry; the sync, the
  statistics, homework, the deck page and the quiz screen all ask the registries.
  - Server: a class in `backend/app/exercises/<key>.py` implementing `Exercise` (`base.py`): the words
    it asks (`pool`), its questions, how an answer from a device is graded and what kind of mistake it
    was, the **skill** it trains (`meaning`, `reading`, `recall` or `writing`), its switches
    (`options`) and whether it can be homework. Register it in `registry.py`.
  - Device: `frontend/src/exercises/<key>/index.ts` with the same logic and its texts, registered in
    `registry.ts`, and `Question.tsx` with its question and feedback, registered in `components.ts`.
    `index.ts` must not import a component: the check scripts load it in Node, which cannot read JSX.
  - Both: add it to `exercises` in `data/exercise-fixtures.json`, with pools and answers. The tests on
    either side fail when the two registries differ.
  - A flash card (`self_graded`) has no questions or grading of its own: both sides only say which
    items it asks and what is shown first (`cards.py`, `cards.ts`).
- **New kind of step in a class** — the same on both sides; nothing else asks for a step's kind.
  - Server: a `StepKind` in `backend/app/steps/<key>.py` (`base.py`): what settings it takes, what a
    student is shown, when it is done and how it is copied. Register it in `registry.py`.
  - Device: `frontend/src/steps/<key>.ts` with its name, texts and what is missing, registered in
    `registry.ts`; its editor in `editors.tsx`, what a student gets in `views.tsx`, and its icon in
    `components/StepIcon.tsx`.
- **New screen** — add a component in `frontend/src/screens/` and one entry in `ROUTES` in
  `frontend/src/navigation/routes.ts`; an entry in `MENU_GROUPS` (same file) puts it in the sidebar,
  `requiresAuth: true` gates it behind sign-in, and `roles: ['teacher', 'admin']` restricts both the
  route and its menu entry.
- **New language** — add a dictionary next to `frontend/src/i18n/en.ts` typed as `Dictionary`, and
  register it in `LANGUAGES`. TypeScript then lists any key you missed. A new language for the
  *meanings* needs no code: KanjiBase's `KANJIBASE_LANGUAGES` decides, and the app offers it after the
  next sync. Give it a name in `src/lib/languages.ts`, or its code is shown.
- **Changing an error message** — a form mistake the server finds (HTTP 422): the wording is in the
  `errors.*` keys of `frontend/src/i18n/en.ts` and `cs.ts`, and the tables at the top of
  `frontend/src/lib/apiErrors.ts` say which message fits which field (`OVERRIDES`, keyed
  `field:type`, e.g. `password:string_too_short`), what a field is called (`FIELD_LABELS`) and what
  each kind of problem says (`BY_TYPE`). The field and the kind are in the 422 response: the last
  item of `loc`, and `type`. Run `npm run check:errors` afterwards. A refusal written in the backend
  (`raise …Error("…")` in `backend/app/services/`) is changed where it is raised.
- **New colour theme** — add a `ThemeDefinition` (light and dark palettes, and the `icon` colours
  the bamboo logo is drawn in) to `frontend/src/theme/palettes.ts`; it appears in Settings
  automatically.
- **Changing the app icon** — replace `frontend/assets/icon_kantanji.png` (square, a transparent
  background, an outline and a fill colour) and run `npm run icons`. It writes every icon from it:
  the app's, Android's adaptive and themed ones, the favicon, the installed web app's, and the two
  layers the logo is recoloured from. The logo in the top bar and the browser tab follow the colour
  theme; an installed app's icon stays indigo, since the browser or the launcher takes it once, at
  install. A built Android app needs `npx expo prebuild --clean -p android` and a rebuild.
- **Marking a screen online-only** — set `requiresOnline: true` in
  `frontend/src/navigation/routes.ts`, or a function of the route's params when only some of its
  pages need the server (as `stats` does: *My progress* works offline, a class's statistics do not).
  `Navigator.tsx`, the sidebar and the home page's cards all ask `needsConnection()`, so they agree.
- **Schema change** — edit `app/db/models.py`, run `alembic revision --autogenerate`, review the
  generated migration, then `alembic upgrade head`.

---

## Current limitations

Deliberate for this stage of the project:

- **The reader's dictionary is the app's own library.** With 80 kanji and 486 words loaded it
  annotates a lot of ordinary text, but it is not a morphological analyser: it cannot pick between
  on and kun readings for a character it only knows in isolation, and it offers every candidate
  instead. Dropping in MeCab/fugashi would only change `TextAnalyzer.analyze`.
- The reader rebuilds its dictionary per request. Fine at this size; worth a cache keyed on the
  deck table if the library grows by orders of magnitude.
  Everything else — accounts, decks, gardens, bamboo — is in Postgres. (Practice no longer uses
  these sessions: it runs on the device.)
- **An app killed in the middle of a set of flash cards loses its ratings.** Stopping or leaving the
  page keeps them.
- Picking the right one of four can be luck, and the schedule still takes it for knowing.
- Passwords use PBKDF2-HMAC-SHA256 at 200k rounds rather than argon2. It is isolated in
  `backend/common/security.py` behind `hash_password`/`verify_password`.
- The deck builder loads a whole deck. It renders one lesson at a time on a desktop and folded
  lessons on a phone, but a deck without lessons is drawn whole; a `FlatList` would be wanted for
  several hundred kanji in one piece.
- **Grading, the furigana engine and the garden rules exist in Python *and* TypeScript**, because
  the device runs them offline. The server stays the judge — it re-grades every synced session and
  replays every garden change — and four checks compare the two sides (see Tests). The duplication
  is still real.
- **Offline homework is dated by the device's clock.** Lateness is judged by when the work was
  finished, which the server cannot measure. It bounds the claim (not in the future, not before the
  homework was set, at most 30 days old) and shows the teacher an *offline* marker, but a student
  who sets their clock back could still hand in "on time".
- **Garden edits on two offline devices can collide.** The server replays them in the order they
  arrive and refuses what no longer fits (bamboo already spent, an item already removed); the
  device shows why. Nothing is merged.
- **Sync runs while the app is open.** There is no background task, so a phone left closed does not
  sync until it is opened again (iOS and Android both ration background work heavily).
- **A new web version takes over on the next launch**, not mid-session — the service worker
  installs it in the background. That is Workbox's default and the safe one for an app holding a
  quiz in progress.
- **The garden art is hand-drawn vector, not generated images.** It scales and themes for free, but
  the style ceiling is flat cartoon illustration and each drawing is coordinates tuned by eye. To
  switch to painted or AI-generated raster art, `src/components/art/index.tsx` is the one place to
  change — swap the registry's components for `<Image>`.
- **Uploading a class's handouts needs a browser.** Decks are imported from a file on a phone too
  (`src/lib/devicePicker.ts`), but a sheet there has to be UTF-8, as the app cannot decode Shift_JIS or
  windows-1250.
- **Do not run `npm audit fix --force` in `frontend/`.** For an advisory deep in a dependency, npm's
  "fix" is often a downgrade that would wreck the project: it has offered `expo@44` and `@52`,
  `react-native-svg@10` and `workbox-cli@2`. Update an Expo app with `npx expo install --check` and
  `npx expo install --fix`, which keep every package on the version its SDK expects, and then plain
  `npm audit fix` (no `--force`).
  - **What `npm audit` still reports:** three moderate advisories, all `css-what` under
    `react-native-svg` → `css-select` 5. Not even the newest `react-native-svg` has a fixed one.
    The app never uses react-native-svg's CSS support (`react-native-svg/css`), so that code is not
    in the bundle. The fixed `css-what` (8.1) is ESM-only and `css-select` 5 loads it with
    `require`, so it is not forced in either.
  - **`overrides` in `package.json`** force fixed versions of three libraries deep in the tools,
    each only under the package that pulls in the old one: `tmp` under `external-editor` (a
    workbox-cli prompt), `glob` under `workbox-build` and `workbox-cli`, and `minimatch` under
    `@expo/fingerprint`. Each was checked against how the tool calls it. When a newer workbox or
    Expo release depends on fixed versions itself, delete the entry; `npm audit` shows whether the
    warning comes back.
  - **Moving to a new Expo SDK:** `npx expo install expo@^58.0.0 --fix` (with the new number), then
    `npx expo-doctor@latest` and `npm run typecheck`. Check that `npm ls expo-modules-core` shows
    it directly under the project: the upgrade to 58 left it in `node_modules/expo/node_modules/`,
    where a clean install does not put it, and that made every C++ path in the Android build 36
    characters longer. Deleting its entry from `package-lock.json` and the folder, then
    `npm install`, puts it back on top. Rebuild the frontend image and the Android app
    (`npx expo prebuild --clean -p android` first), and if you keep the gitignored agent note
    `frontend/AGENTS.md`, point it at the new SDK's docs.
    SDK 58's React Native types refs by instance: `useRef<ViewInstance>`, not `useRef<View>`.
- **Pick one OS for npm.** `node_modules/.bin` gets shell shims on Linux and `.cmd` wrappers on
  Windows, so installing from WSL and then building from PowerShell (or the reverse) leaves a tree
  the other side cannot run. Since the Android toolchain lives on Windows, run npm there.
- **Changing your password does not log out other devices.** Tokens are stateless JWTs with no
  revocation list, so anything issued before the change stays valid until it expires (7 days by
  default, `KANTANJI_ACCESS_TOKEN_TTL_SECONDS`). Revocation would need a token store or a per-user
  token version column.
- **The garden is daylight-only.** The ground surfaces and every drawing use one fixed palette
  regardless of the light/dark setting — a ground that dimmed at night while the trees on it did
  not looked lit from two different worlds.
- **The garden has no collision or depth sorting.** Items paint in the order you give them, so a
  tree placed "behind" another is behind it because you said so, not because it is further away.
  Sorting by `y` would be more automatic and much harder to override deliberately.
- **A neglected garden is driven entirely by the clock, not by a job.** Nothing changes while the app
  is closed; the state is derived from two columns on read. The upside is that it cannot drift out of
  sync, the downside is that there is nowhere to hang a "your garden misses you" notification.
- **One session takes words from at most 20 decks.** Of more, the first 20 are used.

---

## Tests

The in-process suites get their library deck the way production does: `backend/testlib.py` loads the
sample course into an in-process KanjiBase (on a scratch SQLite file), tags a release and runs the
real sync. Give them **a database of their own**: the development stack syncs its own KanjiBase into
its database, and archives library decks it does not recognise.

```bash
cd backend
pip install -r requirements-dev.txt                 # the app's packages, plus pytest and aiosqlite
# once: docker compose exec db psql -U kantanji -c "CREATE DATABASE kantanji_test;"
# Every in-process suite below runs on this database, never on the stack's own `kantanji`.
export KANTANJI_DATABASE_URL=postgresql+asyncpg://kantanji:kantanji@localhost:5432/kantanji_test

# End to end against a real database (creates and deletes its own rows).
python smoke_test.py

# End to end against a running deployment, through the nginx proxy.
python live_check.py http://localhost:3000
```

```bash
# Roles, classrooms, tests and homework.
python teaching_test.py
python live_teaching_check.py http://localhost:3000
```

```bash
# Offline sync: receipts, re-grading, garden replay, offline homework, the deck ETag.
python sync_test.py
# Statistics: classifying mistakes, recording every graded answer, who sees what.
python stats_test.py
# Chests and cards: buying, the streak and practice chests, the collection and its ETag, combining.
python cards_test.py
# The library from KanjiBase: stable ids across changes, following releases or the latest merge,
# lessons, every language's meanings, names, notes, examples and coverage, archiving.
python library_sync_test.py
# KanjiBase itself (and the combined server), on SQLite by default, and KanTanJi's own pytest suites
# (tests/kantanji). Those that need the database are skipped without KANTANJI_DATABASE_URL, and need
# it migrated: python -m alembic upgrade head
python -m pytest
```

```bash
# The device side. check:grading, check:exercises, check:garden, check:garden-images, check:builder, check:tags, check:selection, check:focus, check:words, check:decks, check:plan, check:rows, check:payout, check:evidence, check:queue, check:game-api, check:schedule, check:strokes, check:layout and check:errors need nothing; the rest need the stack up.
cd frontend
npm run check:offline      # all below but check:pwa
npm run check:grading      # TS grading, and meanings per language, vs the shared fixtures
npm run check:exercises    # the registry, the words asked and the grading vs data/exercise-fixtures.json
npm run check:quiz         # generators + grading invariants, distractor fixtures, the outbox payload
npm run check:analyzer     # offline furigana vs the server's own analyser
npm run check:garden       # TS garden rules vs data/care-fixtures.json, and queue replay
npm run check:garden-images # the PNG garden pictures are registered (npm run garden:images)
npm run check:sync         # sessions played by the TS engine, re-graded by the real server
npm run check:builder      # the deck builder's lessons, what ticking them picks, a built deck's own lessons, languages and coverage
npm run check:tags         # tag groups and the filter vs data/tag-filter-fixtures.json, names, counts; homework languages, notes
npm run check:selection    # which words an exercise asks, vs data/selection-fixtures.json
npm run check:decks        # how much of a deck is known, the learning order, its start, and where new words come from
npm run check:plan         # custom practice: which decks, exercises and how many, and handing in a mixed or stopped session
npm run check:rows         # a deck's words and kanji as rows: sorting, finding, changing many at once
npm run check:words        # a selected text on its way into a deck: its words, furigana, KanjiBase match, the decks offered
npm run check:focus        # the class studied for, its decks, lessons and kanji, editing its plan, keeping and handing in choices, syncs taking turns
npm run check:payout       # the combo and the penalties vs data/practice-payout-fixtures.json, and what a game pays
npm run check:evidence     # what an answer counts for by the form of its question, vs data/evidence-fixtures.json
npm run check:queue        # which items a game session is dealt, vs data/queue-fixtures.json
npm run check:game-api     # the game API on the device: what a game sees, grading, what is handed in
npm run check:schedule     # FSRS vs data/schedule-fixtures.json, and which cards a set is made of
npm run check:strokes      # which drawn lines are taken for a stroke, vs data/stroke-fixtures.json
npm run check:layout       # room for the phone's bars and keyboard, and wrapping, in the phone's layout engine
npm run check:errors       # how a server's 422 is worded per field, in English and Czech
npm run check:pwa          # headless Chrome: install, stop the server, practise, read the saved copies, recover
```

```bash
# The web app in a browser (Playwright), against a running stack. It makes its own accounts and decks.
npx playwright install chromium   # once
npm run e2e                       # http://localhost:3000, or set E2E_BASE_URL
```

The device runs TypeScript ports of the grading, distractor, furigana, garden, payout, streak and
tag-filter rules, so they are checked from both sides: every `data/*-fixtures.json` (grading,
distractor, care, practice-payout, streak, tag-filter) is read by `smoke_test.py` *and* by the TS
checks, and `check:analyzer` / `check:sync` compare the ports
against the live backend. `check:sync` earned its place on its first run: it caught the device
previewing half a point for an empty answer to a one-kana word, which the server scores zero.
`check:pwa` reaches the server through a small proxy of its own and closes that to make the server
go away, so the stack itself keeps running. It takes an address (`npm run check:pwa -- http://host:3000`)
and needs a built web app: the development server has no service worker.

`smoke_test.py` covers the furigana parser, the ½-point grading rules, JWT signing and every way a
token can be rejected, deck import/export round-tripping, custom decks, their privacy and their own lessons, the
garden economy, and the reader.

`teaching_test.py` covers role enforcement (including that admin cannot be self-granted), join
codes and their secrecy, cross-teacher isolation, deck sharing being read-only for students, test
validation, the answer key being withheld, deadlines and pass marks, attempts being filed with the
best one standing, and cascading deletes.

The two `live_*` scripts re-check the same flows over HTTP against the deployed containers.
