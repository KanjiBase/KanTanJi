/**
 * Checks which words a choice lets into practice on the device against the
 * server's rule: `data/selection-fixtures.json`, which
 * `backend/tests/kantanji/test_selection.py` checks there. And that a finished
 * session names the choice it was made with, or the server would grade it
 * against other words.
 *
 *   npm run check:selection   # no server needed
 */

import { readFileSync } from 'node:fs';

import { deckVocab } from '../src/offline/generators.ts';
import { buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
import type { DeckDetail } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type Choice = {
  lesson_keys?: string[];
  max_level?: number;
  characters?: string[];
  readable_to?: string;
  word_ids?: string[];
};
type Fixtures = {
  deck: {
    lessons: { key: string; kanji: string[] }[];
    entries: { kanji: string; lesson: string | null; words: { surface: string; lesson?: string; level?: number }[] }[];
  };
  cases: { choice: Choice; words: string[]; why: string }[];
};
const fixtures = JSON.parse(
  readFileSync(new URL('../../data/selection-fixtures.json', import.meta.url), 'utf8'),
) as Fixtures;

const deck = {
  id: 'd',
  title: 'd',
  lessons: fixtures.deck.lessons.map((lesson) => ({ ...lesson, name: lesson.key })),
  entries: fixtures.deck.entries.map(({ words, ...entry }) => ({
    ...entry,
    kana: !entry.kanji,
    onyomi: [],
    kunyomi: [],
    vocab: words.map((word) => ({
      id: word.surface,
      deck_id: 'd',
      kanji: entry.kanji,
      tango_raw: word.surface,
      surface: word.surface,
      reading: word.surface,
      segments: [],
      imi: `meaning of ${word.surface}`,
      labels: [],
      lesson: word.lesson ?? null,
      level: word.level ?? 0,
    })),
  })),
} as unknown as DeckDetail;

const poolOf = (choice: Choice) => ({
  lessonKeys: choice.lesson_keys,
  maxLevel: choice.max_level,
  characters: choice.characters,
  readableTo: choice.readable_to,
  wordIds: choice.word_ids,
});

for (const { choice, words, why } of fixtures.cases) {
  const got = deckVocab(deck, poolOf(choice)).map((word) => word.surface);
  check(JSON.stringify(got) === JSON.stringify(words), `${why}${got.join() === words.join() ? '' : `: got ${got}`}`);
}

const choice: Choice = { characters: ['一', '二', '日'], readable_to: '日' };
const session = buildOfflineSession(deck, 'tango_to_imi', 10, 4, poolOf(choice));
check(session.questions.length === 6, 'a session asks each of the chosen words');
for (const question of session.questions) gradeOffline(session.id, question.id, { optionId: question.options[0].id });
const sent = finishedOperation(session.id)!;
check(
  JSON.stringify(sent.characters) === JSON.stringify(choice.characters) && sent.readable_to === '日' && sent.word_ids === null,
  'what is sent names the same choice',
);

console.log(failures === 0 ? '\nselection: all checks passed' : `\nselection: ${failures} FAILED`);
process.exit(failures === 0 ? 0 : 1);
