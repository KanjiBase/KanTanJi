# Roadmap / Wishlist

Living list of ideas. Edit freely: move a line between sections to change priority,
tick the box when working on the feature or done, adjust tags inline.

## How to read / edit

Each item is one line:

```
- [ ] Title — short note `effort:S|M|L` `area:...` `status:...`
```

- **Priority** = the section the item sits in (P1 → P3, then Someday).
- **Checkbox**: `[ ]` open, `[x]` done (move to *Done* when convenient).
- **effort**: `S` ≈ hours, `M` ≈ days, `L` ≈ week+.
- **area**: `frontend`, `backend`, `infra`, `content`, `mobile`, `design`.
- **status** (optional): `idea` → `planned` → `wip` → `review` → `done`, or `blocked`.

---

## P1 — Now (high importance)

- [ ] **Hot feedback** — quick in-app feedback (button/widget, stored on server) with both feedback and direct-edit link options `effort:S` `area:frontend,backend` `status:idea`
- [ ] **Improve home page** — first page cluttered after login, clearer dashboard with customizable content, CTA `effort:M` `area:frontend,design` `status:idea`
- [ ] Bring into the app kana trainings with visual hints (but check the author rights first!) `effort:M` `area:frontend,backend` `status:idea`
- [ ] Improve the folder structure so it is obvious we host two apps `effort:S` `area:refactoring` `status:idea`
- [x] **Guided classes** — a public class per course, self-paced through checkpoints, start chosen by the learner, warning when it follows another order `effort:L` `area:backend,frontend` `status:wip`
  - Still to do: placement test (adaptive probes per checkpoint, answers kept out of the schedule), admin editing in the app, Playwright flow.
- [x] **Phone feedback (Dec 2026)** — card layout and furigana, tap-to-reveal, Anki fields as notes, word editing, writing practice, practice page and builder, offline noise, auto furigana, karuta and chests `effort:L` `area:frontend,backend` `status:review`
  - Still to do: check on the phone in EN/CS, light/dark; tap-to-reveal in quizzes and the Reader; a "furigana guessed" filter on the deck page; rename the course "Pořadí: Japonský Školní Systém" in KanjiBase (the app already labels it as an order).
- [ ] **Card game limits by server time** — karuta's paid rounds and the wanted card count days by the offset each request sends; key them to a stored offset or a rolling window (games already count by the UTC day they arrive). Bamboo changes are serialised by the garden lock since 2026-12-28 `effort:M` `area:backend` `status:idea`

## P2 — Next (medium importance)

- [ ] **New exercises** — add more exercise types that make sense `effort:M` `area:frontend,content` `status:idea`
  - We could replicate for exaple Anki features with selected things that users like - scheduling, cusotmizeability.
- [x] **Android/iOS integration** — add words via system text selection (select → share / "Add to Kantanji") `effort:L` `area:mobile,backend` `status:review`
  - iOS (share sheet) is written but not built or tried yet: it needs a Mac or EAS and an Apple developer account.
  - Also see Anki features above.
- [ ] **Non-AI design?** — consider hand-made redesign, drop the "AI look" `effort:M` `area:design` `status:idea`

## P3 — Later (nice to have)

- [ ] **MCP** — MCP server over app data (kanji, vocabulary, progress) for AI assistants `effort:M` `area:backend` `status:idea`
- [ ] **RPG game** — the second game of the games plan, on the game API `effort:L` `area:frontend` `status:idea`

## Someday / Maybe

<!-- Park unclear ideas here. -->

- [ ] **WaniKani-compatible API trial (plan H)** — a read-only subset over our data for one client (Tsurukame) to see if it is worth it; the external API's tokens and item references leave room for it `effort:M` `area:backend` `status:idea`

## In progress

- [x] **New game** — tower defence on the game API (`/api/ext/v1` with personal tokens, or on the device offline), the evidence rule, the game deal and payout (2026-12-28) `effort:L` `area:frontend,backend` `status:wip`
  - The Skia prototype was dropped (too plain, one enemy = one question). Its replacement is **Yashiro**, a Godot tower defence on the same API: design in `games/yashiro/DESIGN.md`. Still to do: device-code sign-in, the shrine shop (bamboo), saves, the game itself, web and Android builds, flash-card ratings as a game form.

- [ ] **Bot protection** — rate limiting, captcha / honeypot on sign-up and forms `effort:M` `area:backend` `status:planned`
- [ ] **Multilanguage support** — ensure app supports more languages and has a way of synchronizing; the app now syncs and uses every KanjiBase language, suggesting translations from the app is left `effort:M` `area:backend,frontend` `status:wip`

## Done

<!-- Move finished items here, optionally with date: - [x] Title (2026-12-01) -->

- [x] **Redesign leftovers** — a course says how complete it is in the meaning language; the strokes of the decks being learned come with a sync; class plans take their default exercises from the registry (2026-12-27) `effort:S` `area:frontend` `status:done`

- [x] **Cards as a game** — a card shows how well its kanji is known (a mastered one combines cheaper, chests lean to learned kanji), lesson sets pay per tier, a wanted card each day, karuta with your own cards; the brush font moved to legendary (2026-12-26) `effort:L` `area:frontend,backend` `status:review`
  - Still to do: run the UI in EN/CS, light/dark, narrow; decide whether karuta answers should feed the schedule.

- [x] **KanjiBase's decks instead of copies** — an own deck an order has nearly all of can give way to it, its other words placed one by one and progress kept; bringing a deck from Anki offers the same (2026-12-26) `effort:M` `area:frontend,backend` `status:done`
- [x] **Managing one's decks** — a deck as rows to sort, open one by one and change together; words move between decks, and decks merge, without losing what is known (2026-12-26) `effort:L` `area:frontend,backend` `status:done`
- [x] **Practice of one's own** — custom practice step by step, several decks and exercises in one session, sets of any size, and setups saved under a name (2026-12-26) `effort:L` `area:frontend,backend` `status:done`
- [x] **Moving over from Anki** — an export's cards are recognised as KanjiBase's words, their reviews feed the schedule, and other decks can become one's own (2026-12-26) `effort:L` `area:frontend,backend` `status:done`
- [x] **One Decks page** — the learning order with where you are in it, your decks with progress, shared decks by source; adding and importing start there (2026-12-26) `effort:M` `area:frontend` `status:done`
- [x] **Practise and My progress, redesigned** — any small set in any exercise, favourites, a chart of what is known, and problems that can be filtered and practised (2026-12-24) `effort:L` `area:frontend,backend` `status:done`
- [x] **Flash cards, a schedule and Today** — every answer feeds a spaced-repetition schedule; Practise and home lead with one small set that never turns into a pile; kanji can be drawn (2026-12-24) `effort:L` `area:frontend,backend` `status:done`
- [x] **Keep tests in progress** — a paper being sat is stored in the database, so a restart no longer loses it (2026-12-23) `effort:M` `area:backend` `status:done`
- [x] **Class plan made of steps** — a class follows an ordering and gets its plan from it; units, homework and tests are made of the same steps, which can wait for one another; handouts and readings (2026-12-23) `effort:L` `area:frontend,backend` `status:done`
- [x] **Class curriculum** — a class is entered on purpose and stays entered; its curriculum has units that open on their dates, shows what is done, and can be copied to a new term with the dates worked out (2026-12-23) `effort:L` `area:frontend,backend` `status:done`
- [x] **Class focus** — a class says which decks and lessons it studies; one choice of class drives Practise, My progress and the new Classes page, on every device (2026-12-22) `effort:L` `area:frontend,backend` `status:done`
- [x] **Exercise plug-ins** — an exercise is one module per side; answers name a neutral item and a skill, and a session can mix decks and exercises (2026-12-22) `effort:L` `area:frontend,backend` `status:done`
