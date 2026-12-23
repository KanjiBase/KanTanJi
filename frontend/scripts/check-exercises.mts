/**
 * Checks every exercise on the device against `data/exercise-fixtures.json`,
 * the cases `backend/tests/kantanji/test_exercises.py` checks the server's
 * twins with: which words are asked, and what an answer is worth.
 *
 *   npm run check:exercises            # needs nothing running
 */

import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { cardsOperation } from '../src/offline/cards.ts';
import type { Rating } from '../src/offline/fsrs.ts';
import { DEFAULT_MODE, exercisePool, EXERCISES, getExercise } from '../src/exercises/registry.ts';
import { buildMixedSession, buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
import type { DeckDetail, VocabItem } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type FixtureWord = {
  id: string;
  kb?: string;
  surface: string;
  reading: string;
  cs?: string;
  en?: string;
  imi?: string;
  library?: boolean;
  labels?: string[];
  level?: number;
  lesson?: string;
};
type Pool = { mode: string; language: string; lesson_keys?: string[]; max_level?: number; labels?: string[] };
type Answer = Pool & {
  word: string;
  text?: string;
  chosen?: string;
  rating?: Rating;
  options?: Record<string, boolean>;
  credit: number;
  compared?: string | null;
  why?: string;
};

const here = dirname(fileURLToPath(import.meta.url));
const fixtures = JSON.parse(readFileSync(join(here, '..', '..', 'data', 'exercise-fixtures.json'), 'utf8')) as {
  exercises: { key: string }[];
  deck: { title: string; languages: string[]; lessons: string[]; entries: { kanji: string; lesson?: string; meanings?: Record<string, string>; words: FixtureWord[] }[] };
  pools: (Pool & { words: string[] })[];
  answers: Answer[];
};

function wordOf(kanji: string, raw: FixtureWord): VocabItem {
  const meanings = Object.fromEntries(
    (['cs', 'en'] as const).flatMap((code) => (raw[code] ? [[code, raw[code]]] : [])),
  ) as Record<string, string>;
  return {
    id: raw.id,
    deck_id: 'd',
    kanji,
    tango_raw: raw.surface,
    surface: raw.surface,
    reading: raw.reading,
    segments: [{ text: raw.surface, ruby: raw.reading }],
    imi: raw.imi ?? meanings.cs ?? '',
    meanings,
    library: raw.library ?? true,
    labels: raw.labels ?? [],
    level: raw.level ?? 0,
    lesson: raw.lesson ?? null,
    kb_entity_id: raw.kb ?? null,
  };
}

const deck = {
  id: 'd',
  title: fixtures.deck.title,
  languages: fixtures.deck.languages,
  lessons: fixtures.deck.lessons.map((key) => ({ key, name: key, kanji: [] })),
  entries: fixtures.deck.entries.map((entry) => ({
    kanji: entry.kanji,
    kana: entry.kanji === '',
    kunyomi: [],
    onyomi: [],
    lesson: entry.lesson ?? null,
    meanings: entry.meanings ?? {},
    vocab: entry.words.map((word) => wordOf(entry.kanji, word)),
  })),
} as unknown as DeckDetail;

const poolOf = (item: Pool) => ({
  language: item.language,
  lessonKeys: item.lesson_keys ?? null,
  maxLevel: item.max_level ?? null,
  labels: item.labels ?? null,
});

console.log('--- the registry ---');
const registered = EXERCISES.map((exercise) => ({
  key: exercise.key,
  skill: exercise.skill,
  answer_type: exercise.answerType,
  item_types: exercise.itemTypes,
  options: exercise.options.map((option) => option.key),
  offline: exercise.offline,
  homework: exercise.homework,
  self_graded: exercise.selfGraded,
}));
check(JSON.stringify(registered) === JSON.stringify(fixtures.exercises), 'the exercises are those the server has');
check(DEFAULT_MODE === fixtures.exercises[0].key, `the default is ${DEFAULT_MODE}`);

console.log(`\n--- words asked: ${fixtures.pools.length} pools ---`);
for (const fixture of fixtures.pools) {
  const got = exercisePool(deck, fixture.mode, poolOf(fixture)).map((item) => item.id);
  check(JSON.stringify(got) === JSON.stringify(fixture.words), `${fixture.mode} ${JSON.stringify(poolOf(fixture))}: ${got.join(' ')}`);
}

console.log(`\n--- answers: ${fixtures.answers.length} ---`);
for (const fixture of fixtures.answers) {
  const card = getExercise(fixture.mode)!;
  if (card.selfGraded) {
    const item = card.pool(deck, poolOf(fixture)).find((one) => one.id === fixture.word)!;
    const operation: any = cardsOperation([{ card: { deckId: 'd', exercise: card, item }, rating: fixture.rating! }], {
      language: 'cs', startedAt: '', completedAt: new Date().toISOString(),
    });
    check(
      operation.local_schedule[0].credit === fixture.credit && operation.answers[0].rating === fixture.rating,
      `${fixture.mode} ${fixture.word} <- ${fixture.rating}: ${operation.local_schedule[0].credit}`,
    );
    continue;
  }
  // Every word is asked, with every option there is, so any answer can be given.
  const session = buildOfflineSession(deck, fixture.mode, 100, 100, {
    ...poolOf(fixture),
    options: fixture.options,
  });
  const question = session.questions.find((item) => item.prompt.vocab_id === fixture.word)!;
  const option = question.options.find((item) => item.text === fixture.chosen);
  const label = `${fixture.mode} ${fixture.word} <- ${fixture.chosen ?? JSON.stringify(fixture.text)}`;
  if (fixture.chosen !== undefined && !option) {
    check(false, `${label}: not offered`);
    continue;
  }
  const result = gradeOffline(session.id, question.id, option ? { optionId: option.id } : { text: fixture.text! });
  const ok =
    result.score === fixture.credit &&
    (fixture.compared === undefined || result.expected_text === fixture.compared);
  check(ok, `${label}: ${result.score}, compared with ${result.expected_text}${fixture.why ? `   (${fixture.why})` : ''}`);
}
check(finishedOperation('offline-unknown') === null, 'an unknown session is not handed in');

console.log('\n--- what is handed in ---');
function handIn(session: ReturnType<typeof buildOfflineSession>): any {
  for (const question of session.questions) {
    gradeOffline(session.id, question.id, question.options.length ? { optionId: question.options[0].id } : { text: 'x' });
  }
  return finishedOperation(session.id);
}
const one = handIn(buildOfflineSession(deck, 'tango_to_reading', 100, 4, { language: 'cs', lessonKeys: ['L1'] }));
check(
  one.deck_id === 'd' && one.mode === 'tango_to_reading' && one.lesson_keys[0] === 'L1' && !('decks' in one),
  'one deck and one exercise are named once',
);
check(
  one.answers.every((answer: any) => answer.vocab_id && answer.item && !answer.mode && !answer.deck_id) &&
    one.answers.some((answer: any) => answer.vocab_id === 'school' && answer.item === 'word:kb-school') &&
    one.answers.some((answer: any) => answer.vocab_id === 'minutes' && answer.item === 'word:minutes'),
  'an item goes by its KanjiBase id, a word of my own by its row',
);
const copy = {
  ...deck,
  id: 'copy',
  entries: deck.entries.map((entry) => ({
    ...entry,
    vocab: entry.vocab.map((word) => ({ ...word, id: `copy-${word.id}` })),
  })),
} as DeckDetail;
const mixed = buildMixedSession(
  [
    { deck, exercises: [{ mode: 'tango_to_reading', questionCount: 100 }, { mode: 'imi_to_tango', questionCount: 3 }] },
    { deck: copy, pool: { lessonKeys: ['L1'] }, exercises: [{ mode: 'tango_to_reading', questionCount: 100 }] },
  ],
  4,
  { language: 'cs' },
);
const several = handIn(mixed);
check(
  JSON.stringify(several.decks.map((part: any) => [part.deck_id, part.lesson_keys])) === '[["d",null],["copy",["L1"]]]' &&
    !('mode' in several) && !('deck_id' in several),
  'several decks are listed, each with its part',
);
check(
  several.answers.every((answer: any, index: number) => answer.deck_id && answer.mode === mixed.questions[index].mode),
  'and every answer names its deck and exercise, in the order asked',
);
const asked = several.answers.map((answer: any) => `${answer.mode} ${answer.item}`);
check(
  new Set(asked).size === asked.length && several.answers.some((answer: any) => answer.deck_id === 'copy'),
  'an item two decks have is asked once per exercise',
);

console.log(failures === 0 ? '\nOK' : `\n${failures} FAILED`);
process.exit(failures === 0 ? 0 : 1);
