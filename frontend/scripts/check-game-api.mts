/**
 * Checks the game API on the device (`src/games/api/local.ts`): what a game
 * sees, what an answer counts for, and what a finished session hands in.
 * The server's side of the same contract: `backend/tests/kantanji/test_ext_api.py`
 * and, for what is handed in, `test_game_sync.py`.
 *
 *   npm run check:game-api        # no server needed
 */

import { gameBambooOn, localGameApi, type LocalEnv } from '../src/games/api/local.ts';
import { DEFAULT_RULES } from '../src/offline/garden.ts';
import type { DeckDetail, GardenState, VocabItem } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

const WORDS: [string, string, string, string][] = [
  ['L1', '山', 'やま', 'hora'],
  ['L1', '川', 'かわ', 'řeka'],
  ['L1', '木', 'き', 'strom'],
  ['L1', '花', 'はな', 'květina'],
  ['L2', '水', 'みず', 'voda'],
  ['L2', '火', 'ひ', 'oheň'],
];
const word = (surface: string, reading: string, meaning: string): VocabItem =>
  ({
    id: `w-${surface}`,
    deck_id: 'd',
    kanji: surface,
    tango_raw: surface,
    surface,
    reading,
    segments: [{ text: surface, ruby: reading }],
    imi: meaning,
    meanings: { cs: meaning },
    library: true,
    labels: [],
    level: 0,
    lesson: null,
    kb_entity_id: `kb-${surface}`,
  }) as unknown as VocabItem;
const deck = {
  id: 'd',
  title: 'Deck',
  languages: ['cs'],
  lessons: [
    { key: 'L1', name: 'L1', kanji: [] },
    { key: 'L2', name: 'L2', kanji: [] },
  ],
  entries: WORDS.map(([lesson, surface, reading, meaning]) => ({
    kanji: surface,
    kana: false,
    kunyomi: [reading],
    onyomi: [],
    lesson,
    meanings: {},
    vocab: [word(surface, reading, meaning)],
  })),
} as unknown as DeckDetail;
const MEANING = new Map(WORDS.map(([, surface, , meaning]) => [surface, meaning]));

function env(overrides: Partial<LocalEnv> = {}) {
  const handedIn: Record<string, unknown>[] = [];
  const at = Date.parse('2026-06-10T12:00:00Z');
  const value: LocalEnv = {
    user: { display_name: 'Learner' },
    language: 'cs',
    decks: async () => [deck],
    schedule: async () => ({ states: [], last_cards_at: null }),
    rules: async () => DEFAULT_RULES,
    garden: async () => ({ bamboo: 500 }) as GardenState,
    gameBambooToday: async () => 0,
    handIn: async (fields) => {
      handedIn.push(fields);
    },
    now: () => at,
    ...overrides,
  };
  return { api: localGameApi(value), handedIn };
}

const right = (question: { prompt: { surface: string }; options: { id: string; text: string }[] }) =>
  question.options.find((option) => option.text === MEANING.get(question.prompt.surface))!.id;
const wrong = (question: { prompt: { surface: string }; options: { id: string; text: string }[] }) =>
  question.options.find((option) => option.text !== MEANING.get(question.prompt.surface))!.id;

console.log('a session');
{
  const { api, handedIn } = env();
  const session = await api.start({ deck_ids: ['d'], size: 6, skills: ['meaning', 'reading'], forms: ['choice', 'typed'], app: 'tower' });
  check(session.items.length === 6, 'six items dealt');
  check(session.items.every((item) => Object.keys(item).sort().join() === 'item,standing'), 'items name nothing but themselves');
  check(session.items.every((item) => item.standing === 'new'), 'all new to a learner who knows none');

  const item = session.items[0].item;
  const meaning = await api.ask(session.session_id, { item, skill: 'meaning', form: 'choice' });
  check(meaning.options.length === 4 && !JSON.stringify(meaning).includes('correct'), 'four options, none marked right');
  const reading = await api.ask(session.session_id, { item, skill: 'reading', form: 'typed' });
  check(reading.prompt.reading === '' && reading.options.length === 0, 'a typed reading shows no reading');

  const first = await api.answer(session.session_id, { question_id: meaning.question_id, option_id: right(meaning) });
  check(first.credit === 1 && first.counts === 1 && first.moves_schedule, 'a right pick of four counts fully');
  const again = await api.answer(session.session_id, { question_id: meaning.question_id, option_id: wrong(meaning) });
  check(JSON.stringify(again) === JSON.stringify(first), 'an answer is graded once');
  const typed = await api.answer(session.session_id, {
    question_id: reading.question_id,
    text: WORDS.find(([, surface]) => surface === reading.prompt.surface)![2],
  });
  check(typed.credit === 1, 'a typed reading is graded');

  const two = await api.ask(session.session_id, { item: session.items[1].item, skill: 'meaning', form: 'choice', options: 2 });
  const weak = await api.answer(session.session_id, { question_id: two.question_id, option_id: right(two) });
  check(two.options.length === 2 && weak.credit === 1 && !weak.moves_schedule, 'a pick between two leaves the schedule');

  const finished = await api.finish(session.session_id);
  check(finished.rewards[0].amount === 25, `pays two right answers and one flat pick (${finished.rewards[0].amount})`);
  const op = handedIn[0];
  const answers = op.answers as Record<string, unknown>[];
  check(op.game === 'tower' && answers.length === 3, 'hands in the game and its three answers');
  check(answers[0].options === 4 && answers[1].options === undefined && answers[2].options === 2, 'choices say how many options they offered');
  check(answers[0].chosen_meaning === MEANING.get(meaning.prompt.surface), 'a pick is sent as what was shown');
  check((op.local_schedule as unknown[]).length === 2, 'the pick between two is left out of the schedule');
  check(op.local_bamboo === 25 && op.local_game_bamboo === 25, 'the garden shows what the server will pay');
  check(JSON.stringify(await api.finish(session.session_id)) === JSON.stringify(finished) && handedIn.length === 1, 'finished once');
  let refused = 0;
  try {
    await api.ask(session.session_id, { item, skill: 'meaning', form: 'choice' });
  } catch (error) {
    refused = (error as { status: number }).status;
  }
  check(refused === 409, 'a finished session asks nothing more');
}

console.log('limits');
{
  const { api } = env({ gameBambooToday: async () => 145 });
  const session = await api.start({ deck_ids: ['d'], size: 3 });
  for (const item of session.items) {
    const question = await api.ask(session.session_id, { item: item.item, skill: 'meaning', form: 'choice' });
    await api.answer(session.session_id, { question_id: question.question_id, option_id: right(question) });
  }
  const finished = await api.finish(session.session_id);
  check(finished.rewards[0].amount === 5 && finished.capped, 'the day\'s game bamboo caps the pay');

  const guest = env({ user: null });
  const played = await guest.api.start({ deck_ids: ['d'], size: 1 });
  const question = await guest.api.ask(played.session_id, { item: played.items[0].item, skill: 'meaning', form: 'choice' });
  await guest.api.answer(played.session_id, { question_id: question.question_id, option_id: right(question) });
  const result = await guest.api.finish(played.session_id);
  check(result.rewards[0].amount === 0 && guest.handedIn.length === 1, 'a guest learns but is not paid');

  let status = 0;
  try {
    await guest.api.ask(played.session_id, { item: 'word:other', skill: 'meaning', form: 'choice' });
  } catch (error) {
    status = (error as { status: number }).status;
  }
  check(status === 409, 'nothing asked after the end');
}

console.log('today\'s game bamboo');
{
  const now = Date.parse('2026-06-10T23:30:00Z');
  const garden = { streak_days: [{ day: '2026-06-10', perfect: 0, qualifying: 0, game_bamboo: 40 }] };
  const queued = [
    { kind: 'practice.finished', game: 'tower', completed_at: '2026-06-10T20:00:00.000Z', local_game_bamboo: 30 },
    { kind: 'practice.finished', game: 'tower', completed_at: '2026-06-09T20:00:00.000Z', local_game_bamboo: 99 },
    { kind: 'practice.finished', completed_at: '2026-06-10T20:00:00.000Z', local_bamboo: 50 },
  ];
  check(gameBambooOn(garden, queued, now) === 70, 'synced and queued games of the UTC day, nothing else');
}

if (failures) {
  console.error(`\n${failures} failed`);
  process.exit(1);
}
console.log('\nall passed');
