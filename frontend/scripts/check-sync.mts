/**
 * Plays sessions with the device's quiz engine and hands them in to the real
 * server, checking that the server's re-grade agrees with what the device
 * showed.
 *
 * This is the check that matters most for offline-first practice: the learner
 * sees the device's score and bamboo straight away, and the server decides what
 * actually counts. If the two ports of the grading rules ever drift, a learner
 * would watch their bamboo change after a sync — this catches it first.
 *
 * Uses a throwaway account, so the demo users are untouched.
 *
 *   npm run check:sync                 # needs the stack running
 *   npm run check:sync -- http://host:3000
 */

import { SLOW_SYNC_MS, syncBadge } from '../src/lib/syncBadge.ts';
import { courseLanguages } from '../src/lib/languages.ts';
import { canPractise, CARDS, exercisePool } from '../src/exercises/registry.ts';
import { stateKey, withPractice, type Schedule } from '../src/lib/schedule.ts';
import { dealPlan, MAX_SET } from '../src/lib/practicePlan.ts';
import type { FlashCard } from '../src/lib/today.ts';
import { cardsOperation } from '../src/offline/cards.ts';
import { buildMixedSession, buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
import { creditFor } from '../src/offline/kana.ts';
import { cardsPayout, payoutRules } from '../src/offline/payout.ts';
import { matchesTags, tagGroup } from '../src/lib/tags.ts';
import type { DeckDetail, GardenRules } from '../src/types/index.ts';

const BASE = (process.argv[2] ?? 'http://localhost:3000').replace(/\/+$/, '');
const API = `${BASE}/api/v1`;

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

async function json<T>(path: string, init: RequestInit & { token?: string } = {}): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (init.token) headers.Authorization = `Bearer ${init.token}`;
  const response = await fetch(`${API}${path}`, { ...init, headers });
  if (!response.ok) throw new Error(`${init.method ?? 'GET'} ${path} -> ${response.status} ${await response.text()}`);
  return (await response.json()) as T;
}

function uuid(): string {
  return crypto.randomUUID();
}

const MODES = ['tango_to_imi', 'tango_to_reading', 'imi_to_tango', 'imi_to_reading'];
/** Every exercise, then meaning -> word, written, again with kanji asked for. */
const PLAYS = [
  ...MODES.map((mode) => ({ mode, requireKanji: false })),
  { mode: 'imi_to_reading', requireKanji: true },
];
const isTyped = (mode: string) => mode === 'tango_to_reading' || mode === 'imi_to_reading';

/**
 * Turns hiragana into katakana: the other script is a mistake (wrong kana),
 * and the device and the server must grade it alike.
 */
function katakana(text: string): string {
  return [...text].map((ch) => (ch >= 'ぁ' && ch <= 'ゖ' ? String.fromCharCode(ch.charCodeAt(0) + 0x60) : ch)).join('');
}

async function main(): Promise<void> {
  const name = `sync_check_${uuid().slice(0, 8)}`;
  const { access_token: token } = await json<{ access_token: string }>('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username: name, password: 'password123' }),
  });
  const { rules } = await json<{ rules: GardenRules }>('/garden/shop', { token });
  const perPoint = rules.bamboo_per_point;
  // What each answer pays, combo and penalties included, as the server says.
  const payout = payoutRules(rules);

  const { decks } = await json<{ decks: { id: string }[] }>('/decks', { token });
  const deck = await json<DeckDetail>(`/decks/${encodeURIComponent(decks[0].id)}`, { token });
  console.log(
    `deck ${deck.id}, ${perPoint} bamboo per point, combo ${JSON.stringify(rules.combo_tiers)}, ` +
      `mistakes ${rules.miss_penalty}+${rules.miss_penalty_step} up to ${rules.miss_penalty_max}\n`,
  );

  let rounds = 0;
  const playRounds = async (playDeck: DeckDetail, label: string) => {
    const playVocab = new Map(playDeck.entries.flatMap((entry) => entry.vocab).map((item) => [item.id, item]));
    for (const { mode, requireKanji } of PLAYS) {
      console.log(`--- ${mode}${requireKanji ? ', kanji required' : ''}${label} ---`);
      // The fourth round is all right answers: a combo through every tier.
      for (let round = 0; round < 4; round += 1) {
        const session = buildOfflineSession(playDeck, mode, 12, 4, { payout, options: { require_kanji: requireKanji } });
        let shownBamboo = 0;
        let shownScore = 0;

        session.questions.forEach((question, index) => {
          const item = playVocab.get(question.prompt.vocab_id);
          if (!item) throw new Error('prompt without a word');
          // A spread of answers: right, wrong, and — when typing — one kana off,
          // in katakana, or left empty; writing a word, also its kanji. Varies
          // by round so the mix changes.
          // With kanji asked for, the all-right round types every word as written.
          const pick = round === 3 ? (requireKanji ? 3 : 0) : (index + round) % 5;
          let result;
          if (!isTyped(mode)) {
            // Word -> meaning offers meanings; meaning -> word offers words.
            const shows = mode === 'imi_to_tango' ? item.surface : item.imi;
            const right = question.options.find((option) => option.text === shows);
            const wrong = question.options.find((option) => option.text !== shows);
            result = gradeOffline(session.id, question.id, {
              optionId: (pick === 0 || pick === 3 ? right : wrong ?? right)!.id,
            });
          } else {
            const text =
              pick === 0
                ? item.reading
                : pick === 1
                  ? item.reading.slice(0, -1)
                  : pick === 2
                    ? katakana(item.reading)
                    : pick === 3 && mode === 'imi_to_reading'
                      ? item.surface
                      : '';
            result = gradeOffline(session.id, question.id, { text });
          }
          shownBamboo += result.bamboo_awarded;
          shownScore += result.score;
        });

        const op = finishedOperation(session.id)!;
        // What the session pays: mistakes cost only what it earned, so a bad
        // round comes to 0 — on the results screen, in the queue, on the server.
        const shownTotal = Math.max(0, shownBamboo);
        const payload = Object.fromEntries(Object.entries(op).filter(([key]) => !key.startsWith('local_')));
        const response = await json<{ results: { status: string; score: number; bamboo_awarded: number; reason: string | null }[] }>(
          '/sync',
          {
            method: 'POST',
            token,
            body: JSON.stringify({
              operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
            }),
          },
        );
        const outcome = response.results[0];
        check(
          outcome.status === 'applied' &&
            outcome.score === shownScore &&
            outcome.bamboo_awarded === shownTotal &&
            op.local_bamboo === shownTotal,
          `round ${round + 1}: device showed ${shownScore} pts / ${shownTotal} bamboo (answers ${shownBamboo}), server gave ${outcome.score} / ${outcome.bamboo_awarded}${outcome.reason ? ` (${outcome.reason})` : ''}`,
        );
        rounds += 1;
      }
    }
  };
  await playRounds(deck, '');

  // A deck of one's own holding words with no kanji (its kana section): the
  // same pool, and the same grading, on both sides.
  const exported = await json<{ kanji: string; vocab: { tango: string; imi: string }[] }[]>(
    `/decks/${encodeURIComponent(deck.id)}/export`,
    { token },
  );
  const kanaDeck = await json<{ deck: { id: string } }>('/decks/import', {
    method: 'POST',
    token,
    body: JSON.stringify({
      slug: 'sync-kana',
      title: 'Kana words',
      entries: [
        ...exported.slice(0, 3),
        {
          kanji: '',
          vocab: [
            { tango: 'ちょっと', imi: 'trochu, chvilku' },
            { tango: 'すこし', imi: 'trochu' },
            { tango: 'とても', imi: 'velmi' },
            { tango: 'ここ', imi: 'tady, zde' },
            { tango: 'テレビ', imi: 'televize' },
            { tango: 'ラジオ', imi: 'rádio' },
            { tango: 'カメラ', imi: 'fotoaparát' },
            { tango: 'コーヒー', imi: 'káva' },
          ],
        },
      ],
    }),
  });
  const withKana = await json<DeckDetail>(`/decks/${encodeURIComponent(kanaDeck.deck.id)}`, { token });
  check(withKana.entries.some((entry) => entry.kana && entry.kanji === ''), 'the kana words arrive as the kana section');
  await playRounds(withKana, ', with kana words');

  // One session of both decks and every exercise: the combo runs across them.
  console.log('--- several decks and exercises in one session ---');
  for (const every of [1, 2, 4]) {
    const session = buildMixedSession(
      [deck, withKana].map((from) => ({
        deck: from,
        exercises: MODES.map((mode) => ({ mode, questionCount: 5 })),
      })),
      4,
      { payout, options: { require_kanji: true } },
    );
    const words = new Map(
      [deck, withKana].flatMap((from) => from.entries.flatMap((entry) => entry.vocab)).map((item) => [item.id, item]),
    );
    session.questions.forEach((question, index) => {
      const item = words.get(question.prompt.vocab_id)!;
      const wrong = every > 1 && index % every === 0;
      const mode = question.mode!;
      const shows = mode === 'imi_to_tango' ? item.surface : item.imi;
      const text = mode === 'imi_to_reading' ? item.surface : item.reading;
      gradeOffline(
        session.id,
        question.id,
        isTyped(mode)
          ? { text: wrong ? 'x' : text }
          : { optionId: question.options.find((option) => (option.text === shows) !== wrong)!.id },
      );
    });
    const op = finishedOperation(session.id)!;
    const payload = Object.fromEntries(Object.entries(op).filter(([key]) => !key.startsWith('local_')));
    const response = await json<{ results: { status: string; score: number; bamboo_awarded: number; reason: string | null }[] }>(
      '/sync',
      {
        method: 'POST',
        token,
        body: JSON.stringify({
          operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
        }),
      },
    );
    const outcome = response.results[0];
    check(
      outcome.status === 'applied' &&
        outcome.score === op.local_score &&
        outcome.bamboo_awarded === op.local_bamboo &&
        new Set(session.questions.map((question) => question.mode)).size === MODES.length,
      `${session.questions.length} questions: device ${op.local_score} pts / ${op.local_bamboo} bamboo, server ${outcome.score} / ${outcome.bamboo_awarded}${outcome.reason ? ` (${outcome.reason})` : ''}`,
    );
    rounds += 1;
  }

  // Flash cards: paid by how many, up to so many a day, and scheduled like here.
  console.log('--- flash cards ---');
  const cardExercise = CARDS[0];
  const sync = async (fields: Record<string, unknown>) => {
    const payload = Object.fromEntries(Object.entries(fields).filter(([key]) => !key.startsWith('local_')));
    const { results } = await json<{ results: { status: string; bamboo_awarded: number; reason: string | null }[] }>('/sync', {
      method: 'POST',
      token,
      body: JSON.stringify({ operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }] }),
    });
    return results[0];
  };
  const allCards = dealPlan(
    { exercises: [cardExercise.key], decks: [{ deck_id: withKana.id, lesson: null }], count: MAX_SET },
    { decks: [withKana], room: null, learning: { order: null, active: null } },
    { schedule: { states: [], last_cards_at: null }, language: null, now: Date.now() },
  ) as FlashCard[];
  check(allCards.length > 0, `${allCards.length} cards in the deck`);
  let ratedToday = 0;
  for (const ratings of [['again', 'hard', 'good'], ['good'], ['again']] as const) {
    const before = await json<Schedule>('/schedule', { token });
    const rated = allCards.map((card, index) => ({ card, rating: ratings[index % ratings.length] }));
    const fields = cardsOperation(rated, { language: null, startedAt: new Date().toISOString(), completedAt: new Date().toISOString() });
    const outcome = await sync(fields);
    const pays = cardsPayout(ratedToday, rated.length, rules);
    ratedToday += rated.length;
    check(outcome.status === 'applied' && outcome.bamboo_awarded === pays, `${rated.length} cards: device ${pays} bamboo, server ${outcome.bamboo_awarded}${outcome.reason ? ` (${outcome.reason})` : ''}`);
    const mine = withPractice(before, [{ ...fields, op_id: '', kind: 'practice.finished', created_at: '' }]);
    const theirs = new Map((await json<Schedule>('/schedule', { token })).states.map((state) => [stateKey(state.item, state.skill), state]));
    const differs = mine.states.filter((state) => {
      const other = theirs.get(stateKey(state.item, state.skill));
      return !other || Math.abs(other.stability - state.stability) > 1e-3 * state.stability || Math.abs(other.difficulty - state.difficulty) > 1e-3;
    });
    check(differs.length === 0 && mine.states.length === theirs.size, `the schedule is the same on both sides (${theirs.size} states, ${differs.length} differ)`);
  }

  // A KanjiBase course, when the server has one: a session limited to one
  // lesson and to words readable at that point, with meanings asked in
  // another language than the primary one where the course has enough of them.
  // The server must agree on the pool (a word outside it would be rejected)
  // and on the grading in that language.
  const course = (await json<{ decks: { id: string; lesson_count?: number }[] }>('/decks', { token })).decks.find(
    (item) => (item.lesson_count ?? 0) > 0,
  );
  if (course) {
    const courseDeck = await json<DeckDetail>(`/decks/${encodeURIComponent(course.id)}`, { token });
    const part = [...courseLanguages([courseDeck])]
      .reverse()
      .flatMap((language) => (courseDeck.lessons ?? []).map((lesson) => ({ language, lesson: lesson.key })))
      .find(({ language, lesson }) =>
        MODES.every((mode) =>
          canPractise(mode, exercisePool(courseDeck, mode, { lessonKeys: [lesson], maxLevel: 0, language }).length),
        ),
      );
    if (!part) throw new Error('no lesson of the course can be practised in any language');
    console.log(`--- a KanjiBase course, one lesson, meanings in ${part.language} ---`);
    const courseVocab = new Map(
      courseDeck.entries.flatMap((entry) => entry.vocab).map((item) => [item.id, item]),
    );
    for (const mode of MODES) {
      const session = buildOfflineSession(courseDeck, mode, 8, 4, {
        payout,
        lessonKeys: [part.lesson],
        maxLevel: 0,
        language: part.language,
      });
      let shownScore = 0;
      session.questions.forEach((question, index) => {
        const item = courseVocab.get(question.prompt.vocab_id)!;
        const result =
          !isTyped(mode)
            ? gradeOffline(session.id, question.id, { optionId: question.options[index % question.options.length].id })
            : gradeOffline(session.id, question.id, { text: index % 2 ? item.reading : item.reading.slice(0, -1) });
        shownScore += result.score;
      });
      const op = finishedOperation(session.id)!;
      const payload = Object.fromEntries(Object.entries(op).filter(([key]) => !key.startsWith('local_')));
      const response = await json<{ results: { status: string; score: number; reason: string | null }[] }>('/sync', {
        method: 'POST',
        token,
        body: JSON.stringify({
          operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
        }),
      });
      const outcome = response.results[0];
      check(
        outcome.status === 'applied' && outcome.score === shownScore,
        `${mode}, lesson ${part.lesson}: device ${shownScore}, server ${outcome.score}${outcome.reason ? ` (${outcome.reason})` : ''}`,
      );
      rounds += 1;
    }
  }

  // Practice limited to word tags (KanjiBase's labels on the course): the
  // device and the server must draw the same pool, or the server refuses it.
  if (course) {
    const courseDeck = await json<DeckDetail>(`/decks/${encodeURIComponent(course.id)}`, { token });
    // Tags from two groups where some words have both (e.g. a Genki lesson
    // and a word type), so the session tests "one from each group"; else the
    // two commonest tags, any group.
    const tagged = new Map<string, number>();
    const pairs = new Map<string, number>();
    for (const item of courseDeck.entries.flatMap((entry) => entry.vocab)) {
      const labels = item.labels ?? [];
      for (const tag of labels) tagged.set(tag, (tagged.get(tag) ?? 0) + 1);
      for (const a of labels) {
        for (const b of labels) {
          if (a < b && tagGroup(a) !== tagGroup(b)) pairs.set(`${a}\t${b}`, (pairs.get(`${a}\t${b}`) ?? 0) + 1);
        }
      }
    }
    const bestPair = [...pairs].sort((a, b) => b[1] - a[1])[0];
    const tags = bestPair
      ? bestPair[0].split('\t')
      : [...tagged].sort((a, b) => b[1] - a[1]).slice(0, 2).map(([tag]) => tag);
    if (tags.length === 0) {
      console.log('--- (the course has no word tags: tag sessions skipped) ---');
    } else {
      console.log(`--- the course, words tagged ${tags.join(' + ')} (groups: ${tags.map(tagGroup).join(', ')}) ---`);
      for (const mode of MODES) {
        const session = buildOfflineSession(courseDeck, mode, 6, 4, { payout, labels: tags });
        const op = finishedOperation(session.id);
        if (!op) {
          session.questions.forEach((question) =>
            gradeOffline(session.id, question.id, isTyped(mode) ? { text: 'x' } : { optionId: question.options[0].id }),
          );
        }
        const done = finishedOperation(session.id)!;
        const everyTagged = session.questions.every((question) => {
          const item = courseDeck.entries.flatMap((entry) => entry.vocab).find((word) => word.id === question.prompt.vocab_id);
          return matchesTags(item?.labels, tags);
        });
        const payload = Object.fromEntries(Object.entries(done).filter(([key]) => !key.startsWith('local_')));
        const response = await json<{ results: { status: string; score: number; reason: string | null }[] }>('/sync', {
          method: 'POST',
          token,
          body: JSON.stringify({
            operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
          }),
        });
        const outcome = response.results[0];
        check(
          everyTagged && outcome.status === 'applied' && outcome.score === done.local_score,
          `${mode}, tags ${tags.join('/')}: every word tagged, device ${done.local_score}, server ${outcome.score}${outcome.reason ? ` (${outcome.reason})` : ''}`,
        );
        rounds += 1;
      }
    }
  }

  // A deck of one's own arranged into lessons: its kanji by lesson, and its
  // words without kanji filed one by one. A session on one lesson must draw
  // the same pool on both sides, kana words included.
  {
    const lessonDeck = await json<{ deck: { id: string } }>('/decks/import', {
      method: 'POST',
      token,
      body: JSON.stringify({
        slug: 'sync-lessons',
        title: 'Lessons of my own',
        entries: [
          ...exported.slice(0, 4).map((entry, index) => ({ ...entry, lesson: index < 2 ? 'One' : 'Two' })),
          {
            kanji: '',
            vocab: [
              { tango: 'ちょっと', imi: 'trochu', lesson: 'One' },
              { tango: 'すこし', imi: 'málo', lesson: 'One' },
              { tango: 'とても', imi: 'velmi', lesson: 'Two' },
              { tango: 'テレビ', imi: 'televize', lesson: 'Two' },
            ],
          },
        ],
      }),
    });
    const ownDeck = await json<DeckDetail>(`/decks/${encodeURIComponent(lessonDeck.deck.id)}`, { token });
    const one = ownDeck.lessons?.[0]?.key ?? null;
    const lessonOf = new Map(
      ownDeck.entries.flatMap((entry) => entry.vocab.map((item) => [item.id, item.lesson ?? entry.lesson ?? null])),
    );
    console.log('--- a deck of my own, its first lesson (kana words included) ---');
    for (const mode of MODES) {
      const session = buildOfflineSession(ownDeck, mode, 8, 4, {
        payout,
        lessonKeys: one ? [one] : null,
      });
      session.questions.forEach((question, index) =>
        gradeOffline(
          session.id,
          question.id,
          isTyped(mode) ? { text: index % 2 ? 'x' : '' } : { optionId: question.options[index % question.options.length].id },
        ),
      );
      const done = finishedOperation(session.id)!;
      const inLesson = session.questions.every((question) => lessonOf.get(question.prompt.vocab_id) === one);
      const payload = Object.fromEntries(Object.entries(done).filter(([key]) => !key.startsWith('local_')));
      const response = await json<{ results: { status: string; score: number; reason: string | null }[] }>('/sync', {
        method: 'POST',
        token,
        body: JSON.stringify({
          operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
        }),
      });
      const outcome = response.results[0];
      check(
        Boolean(one) && inLesson && outcome.status === 'applied' && outcome.score === done.local_score,
        `${mode}, own lesson: ${session.questions.length} questions all in it, device ${done.local_score}, server ${outcome.score}${outcome.reason ? ` (${outcome.reason})` : ''}`,
      );
      rounds += 1;
    }
    await fetch(`${API}/decks/${encodeURIComponent(lessonDeck.deck.id)}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
  }

  // The credit rule itself, from the same table both sides use.
  check(creditFor(0) === 1 && creditFor(1) === 0.5 && creditFor(2) === 0, 'credit rule: 1 / 0.5 / 0');

  // What the header says about syncing: nothing while all is well.
  const calm = { status: 'idle', problem: null, pendingCount: 0, isOnline: true, autoAllowed: true, syncingFor: 0 } as const;
  check(syncBadge(calm) === null && syncBadge({ ...calm, status: 'syncing', syncingFor: 2000 }) === null, 'sync badge: quiet while syncing goes well');
  check(syncBadge({ ...calm, status: 'syncing', syncingFor: SLOW_SYNC_MS }) === 'slow', 'sync badge: a sync that takes long says so');
  check(syncBadge({ ...calm, pendingCount: 3 }) === null && syncBadge({ ...calm, pendingCount: 3, isOnline: false }) === 'pending', 'sync badge: answers kept on the device, offline');
  check(syncBadge({ ...calm, pendingCount: 3, autoAllowed: false }) === 'pending', 'sync badge: or waiting for Wi-Fi, where tapping it syncs now');
  check(syncBadge({ ...calm, status: 'error', problem: 'server' }) === 'failed' && syncBadge({ ...calm, status: 'error', problem: 'network', isOnline: false }) === null, 'sync badge: a server that refuses, not a lost connection');
  check(syncBadge({ ...calm, problem: 'auth', pendingCount: 2 }) === 'signIn', 'sync badge: signed out first');

  if (failures > 0) {
    console.error(`\n${failures} failure(s)`);
    process.exit(1);
  }
  console.log(`\nOK — ${rounds} sessions graded identically on the device and on the server`);
}

main().catch((error) => {
  console.error(error instanceof Error ? error.stack : error);
  process.exit(1);
});
