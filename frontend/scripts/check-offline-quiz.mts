/**
 * Checks the offline quiz engine against a real deck.
 *
 * The generators and grading run on-device when offline, so nothing on the
 * server validates them. This asserts the invariants the UI depends on, and
 * that grading agrees with the server's rules.
 *
 *   npm run check:quiz                 # needs the stack running
 *   npm run check:quiz -- http://host:3000
 */

import { buildOfflineSession, gradeOffline } from '../src/offline/session.ts';
import type { DeckDetail } from '../src/types/index.ts';

const BASE = (process.argv[2] ?? 'http://localhost:3000').replace(/\/+$/, '');
const API = `${BASE}/api/v1`;

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

async function main(): Promise<void> {
  const { decks } = (await (await fetch(`${API}/decks`)).json()) as { decks: { id: string }[] };
  const deck = (await (
    await fetch(`${API}/decks/${encodeURIComponent(decks[0].id)}`)
  ).json()) as DeckDetail;
  console.log(`deck ${deck.id}: ${deck.kanji_count} kanji, ${deck.vocab_count} words\n`);

  // ---------------------------------------------------------- choice mode --
  console.log('--- tango_to_imi ---');
  const choice = buildOfflineSession(deck, 'tango_to_imi', 10, 4);

  check(choice.questions.length === 10, 'asked for 10 questions, got 10');
  check(choice.answer_type === 'choice', 'answer_type is choice');
  check(choice.progress.max_score === 10, 'max_score is 10');
  check(choice.assignment_id === null, 'not tied to homework');
  check(
    choice.questions.every((q) => q.options.length === 4),
    'every question has 4 options',
  );
  check(
    choice.questions.every((q) => new Set(q.options.map((o) => o.text)).size === 4),
    'no duplicate option text (the distinct-meaning rule)',
  );
  check(
    choice.questions.every((q) => q.options.some((o) => o.text === q.prompt.surface) === false),
    'options are meanings, not the prompt itself',
  );
  check(
    choice.questions.every((q) => q.prompt.reading.length > 0),
    'choice questions keep their reading (furigana is shown)',
  );

  // Grading: the correct option is the one whose text is the prompt's meaning.
  const vocabBySurface = new Map(
    deck.entries.flatMap((e) => e.vocab).map((item) => [item.surface, item]),
  );
  let gradedCorrect = 0;
  let gradedWrong = 0;
  for (const question of choice.questions) {
    const meaning = vocabBySurface.get(question.prompt.surface)?.imi;
    const right = question.options.find((o) => o.text === meaning);
    if (!right) continue;
    const result = gradeOffline(choice.id, question.id, { optionId: right.id });
    if (result.is_correct && result.score === 1) gradedCorrect += 1;
    if (result.correct_option_id !== right.id) gradedWrong += 1;
  }
  check(gradedCorrect > 0, `grading the right option scores 1 (${gradedCorrect} checked)`);
  check(gradedWrong === 0, 'correct_option_id always matches the meaning');
  check(
    choice.questions.every((q) => {
      const again = (() => {
        try {
          gradeOffline(choice.id, q.id, { optionId: q.options[0].id });
          return true;
        } catch {
          return false;
        }
      })();
      return again;
    }),
    'grading is callable for every question',
  );

  // ----------------------------------------------------------- text mode --
  console.log('\n--- tango_to_reading ---');
  const typed = buildOfflineSession(deck, 'tango_to_reading', 8, 4);

  check(typed.answer_type === 'text', 'answer_type is text');
  check(
    typed.questions.every((q) => q.options.length === 0),
    'typed questions ship no options',
  );
  check(
    typed.questions.every((q) => q.prompt.reading === ''),
    'the reading is withheld from the prompt',
  );
  check(
    typed.questions.every((q) => q.prompt.segments.every((s) => s.ruby === null)),
    'the furigana is withheld too (it would give the answer away)',
  );
  check(
    typed.questions.every((q) => /[㐀-䶿一-鿿]/.test(q.prompt.surface)),
    'every prompt actually contains kanji',
  );

  // Grading the exact reading, one character off, and nonsense.
  const first = typed.questions[0];
  const truth = vocabBySurface.get(first.prompt.surface)?.reading ?? '';
  const exact = gradeOffline(typed.id, first.id, { text: truth });
  check(exact.score === 1 && exact.is_correct, `exact reading scores 1 (${first.prompt.surface} = ${truth})`);
  check(exact.expected_text === truth, 'expected_text is revealed after answering');
  check(exact.bamboo_awarded === 0, 'offline answers award no bamboo');
  check(exact.submission === null, 'offline answers file no submission');

  const second = typed.questions[1];
  const truth2 = vocabBySurface.get(second.prompt.surface)?.reading ?? '';
  const nearMiss = truth2.slice(0, -1) + (truth2.endsWith('あ') ? 'い' : 'あ');
  const half = gradeOffline(typed.id, second.id, { text: nearMiss });
  check(half.score === 0.5, `one character off scores 0.5 (${nearMiss} vs ${truth2})`);
  check(
    half.diff.length > 0 && half.diff.some((cell) => cell.status !== 'match'),
    'the diff marks the wrong character',
  );

  const third = typed.questions[2];
  const miss = gradeOffline(typed.id, third.id, { text: 'ぬぬぬぬぬぬ' });
  check(miss.score === 0 && !miss.is_correct, 'nonsense scores 0');

  check(
    miss.progress.answered === 3 && miss.progress.score === 1.5,
    `progress accumulates (${miss.progress.answered} answered, ${miss.progress.score} points)`,
  );

  // ------------------------------------------------------------ safety ----
  console.log('\n--- safety ---');
  let expired = false;
  try {
    gradeOffline('offline-not-a-session', first.id, { text: 'x' });
  } catch {
    expired = true;
  }
  check(expired, 'grading an unknown session is rejected');

  // Building a new session must invalidate the old one's answer key.
  buildOfflineSession(deck, 'tango_to_imi', 2, 4);
  let stale = false;
  try {
    gradeOffline(typed.id, typed.questions[3].id, { text: 'x' });
  } catch {
    stale = true;
  }
  check(stale, 'a superseded session no longer grades (no key left in memory)');

  if (failures > 0) {
    console.error(`\n${failures} failure(s)`);
    process.exit(1);
  }
  console.log('\nOK — the offline quiz engine behaves');
}

main().catch((error) => {
  console.error(error instanceof Error ? error.stack : error);
  process.exit(1);
});
