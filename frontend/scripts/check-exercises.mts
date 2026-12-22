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

import { exercisePool } from '../src/offline/generators.ts';
import { buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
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
  options?: Record<string, boolean>;
  credit: number;
  compared?: string | null;
  why?: string;
};

const here = dirname(fileURLToPath(import.meta.url));
const fixtures = JSON.parse(readFileSync(join(here, '..', '..', 'data', 'exercise-fixtures.json'), 'utf8')) as {
  deck: { title: string; languages: string[]; lessons: string[]; entries: { kanji: string; lesson?: string; words: FixtureWord[] }[] };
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
    vocab: entry.words.map((word) => wordOf(entry.kanji, word)),
  })),
} as unknown as DeckDetail;

const poolOf = (item: Pool) => ({
  language: item.language,
  lessonKeys: item.lesson_keys ?? null,
  maxLevel: item.max_level ?? null,
  labels: item.labels ?? null,
});

console.log(`--- words asked: ${fixtures.pools.length} pools ---`);
for (const fixture of fixtures.pools) {
  const got = exercisePool(deck, fixture.mode, poolOf(fixture)).map((item) => item.id);
  check(JSON.stringify(got) === JSON.stringify(fixture.words), `${fixture.mode} ${JSON.stringify(poolOf(fixture))}: ${got.join(' ')}`);
}

console.log(`\n--- answers: ${fixtures.answers.length} ---`);
for (const fixture of fixtures.answers) {
  // Every word is asked, with every option there is, so any answer can be given.
  const session = buildOfflineSession(deck, fixture.mode, 100, 100, {
    ...poolOf(fixture),
    requireKanji: fixture.options?.require_kanji,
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

console.log(failures === 0 ? '\nOK' : `\n${failures} FAILED`);
process.exit(failures === 0 ? 0 : 1);
