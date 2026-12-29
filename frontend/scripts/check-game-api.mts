/**
 * Checks the game API on the device (`src/games/api/local.ts`): what a game
 * sees, what an answer counts for, and what a finished session hands in.
 * The server's side of the same contract: `backend/tests/kantanji/test_ext_api.py`
 * and, for what is handed in, `test_game_sync.py`.
 *
 *   npm run check:game-api        # no server needed
 */

import { refOf, type Item } from '../src/exercises/items.ts';
import { decksToDeal, gameBambooOn, lastPractised, localGameApi, type LocalEnv } from '../src/games/api/local.ts';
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
const deckOf = (id: string, words: [string, string, string, string][]) =>
  ({
    id,
    title: 'Deck',
    languages: ['cs'],
    lessons: [
      { key: 'L1', name: 'L1', kanji: [] },
      { key: 'L2', name: 'L2', kanji: [] },
    ],
    entries: words.map(([lesson, surface, reading, meaning]) => ({
      kanji: surface[0],
      kana: false,
      kunyomi: [reading],
      onyomi: [],
      lesson,
      meanings: {},
      vocab: [word(surface, reading, meaning)],
    })),
  }) as unknown as DeckDetail;
const deck = deckOf('d', WORDS);
const FAMILIES: [string, string, string, string][] = [
  ['L1', '山', 'やま', 'hora'],
  ['L1', '川', 'かわ', 'řeka'],
  ['L1', '火山', 'かざん', 'sopka'],
  ['L1', '小川', 'おがわ', 'potok'],
  ['L2', '見る', 'みる', 'vidět'],
  ['L2', '大きい', 'おおきい', 'velký'],
];
const familyDeck = deckOf('families', FAMILIES);
const MEANING = new Map([...WORDS, ...FAMILIES].map(([, surface, , meaning]) => [surface, meaning]));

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
  check(session.items.every((item) => Object.keys(item).sort().join() === 'item,standing,traits'), 'items carry only their standing and traits');
  check(
    !WORDS.some(([, surface, reading, meaning]) =>
      [surface, reading, meaning].some((text) => JSON.stringify(session.items.map((item) => item.traits)).includes(text)),
    ),
    'traits name no word, reading or meaning',
  );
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

console.log('traits');
{
  const { api } = env({ decks: async () => [familyDeck] });
  const byWord = async () => {
    const session = await api.start({ deck_ids: ['families'], size: 6, mix: 'new' });
    const found = new Map<string, (typeof session.items)[number]['traits']>();
    for (const item of session.items) {
      const question = await api.ask(session.session_id, { item: item.item, skill: 'meaning', form: 'choice' });
      found.set(question.prompt.surface, item.traits);
    }
    return found;
  };
  const traits = await byWord();
  const kinds = { 山: 'noun', 川: 'noun', 火山: 'noun', 小川: 'noun', 見る: 'verb', 大きい: 'adjective' };
  check(
    traits.size === 6 && Object.entries(kinds).every(([surface, kind]) => traits.get(surface)?.kind === kind),
    'kind from the word: noun, verb, adjective',
  );
  check(
    ['山', '川', '火山', '小川'].every((surface) => traits.get(surface)?.level === 1) &&
      ['見る', '大きい'].every((surface) => traits.get(surface)?.level === 3),
    'level from the lesson: the first of two is 1, the second 3',
  );
  const [mountain] = traits.get('山')!.families;
  const [river] = traits.get('川')!.families;
  check(
    traits.get('火山')!.families[1] === mountain && traits.get('小川')!.families[1] === river && mountain !== river,
    'words sharing a kanji share its family',
  );
  check(traits.get('見る')!.families.length === 1 && traits.get('大きい')!.families.length === 1, 'one family per kanji');
  const again = await byWord();
  check(again.get('山')!.families[0] !== mountain, 'families are drawn again for each session');
}

console.log('decks when a session names none');
{
  const noon = Date.parse('2026-06-10T12:00:00Z');
  check(
    decksToDeal(['a', 'b', 'c', 'd', 'e', 'f', 'g'], new Map([['f', noon], ['c', noon - 3 * 86_400_000], ['e', noon - 3_600_000]])).join() ===
      'f,e,c,a,b',
    'practised most recently first, then as listed, five at most',
  );
  check(decksToDeal(['a', 'b', 'c'], new Map([['c', noon], ['b', noon]])).join() === 'b,c,a', 'a tie keeps the listed order');
  const volcano = refOf({ type: 'word', id: 'w-火山', word: word('火山', 'かざん', 'sopka') } as Item);
  const state = (item: string, at: string) =>
    ({ item, skill: 'meaning', stability: 1, difficulty: 5, last_reviewed_at: at, reviews: 1, lapses: 0 }) as const;
  const recent = lastPractised([deck, familyDeck], [state(volcano, '2026-06-09T10:00:00Z')]);
  check(recent.size === 1 && recent.get('families') === Date.parse('2026-06-09T10:00:00Z'), 'a deck is as recent as its last reviewed word');

  const { api } = env({
    decks: async () => [deck, familyDeck],
    schedule: async () => ({ states: [state(volcano, '2026-06-09T10:00:00Z')], last_cards_at: null }),
  });
  const session = await api.start({ size: 30, mix: 'mixed' });
  const surfaces = new Set<string>();
  for (const item of session.items) {
    surfaces.add((await api.ask(session.session_id, { item: item.item, skill: 'meaning', form: 'choice' })).prompt.surface);
  }
  check(surfaces.has('火山') && surfaces.has('水'), 'dealt from the decks it chose');
}

console.log('hints');
{
  const { api, handedIn } = env();
  const session = await api.start({ deck_ids: ['d'], size: 3 });
  const [shown, plain] = session.items;
  const hint = await api.hint(session.session_id, shown.item);
  check(MEANING.get(hint.surface) === hint.meaning && hint.reading !== '', 'a hint shows the word, its reading and meaning');
  check(JSON.stringify(await api.hint(session.session_id, shown.item)) === JSON.stringify(hint), 'asking again shows the same');
  const question = await api.ask(session.session_id, { item: shown.item, skill: 'meaning', form: 'choice' });
  const result = await api.answer(session.session_id, { question_id: question.question_id, option_id: right(question) });
  check(result.credit === 1 && result.counts === 0.5, 'after a hint a right answer counts half');
  const other = await api.ask(session.session_id, { item: plain.item, skill: 'meaning', form: 'choice' });
  const full = await api.answer(session.session_id, { question_id: other.question_id, option_id: right(other) });
  check(full.counts === 1, 'other items count fully');
  await api.finish(session.session_id);
  const answers = handedIn[0].answers as Record<string, unknown>[];
  check(answers[0].hinted === true && answers[1].hinted === undefined, 'the hinted answer is handed in as hinted');

  let status = 0;
  try {
    await api.hint(session.session_id, 'word:other');
  } catch (error) {
    status = (error as { status: number }).status;
  }
  check(status === 409, 'no hint after the end');

  const known = env({
    schedule: async () => ({
      states: [
        { item: shown.item, skill: 'meaning', stability: 30, difficulty: 5, last_reviewed_at: '2026-06-09T00:00:00Z', reviews: 3, lapses: 0 },
      ],
      last_cards_at: null,
    }),
  });
  const review = await known.api.start({ deck_ids: ['d'], size: 6, mix: 'mixed' });
  const learnt = review.items.find((item) => item.item === shown.item);
  let refused = 0;
  try {
    await known.api.hint(review.session_id, shown.item);
  } catch (error) {
    refused = (error as { status: number }).status;
  }
  check(learnt !== undefined && learnt.standing !== 'new' && refused === 422, `only a new word gets a hint (${learnt?.standing})`);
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
