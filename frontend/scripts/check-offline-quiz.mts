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

import { buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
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
  // Answer whatever the loop above left, so the session finishes…
  for (const q of choice.questions) {
    try {
      gradeOffline(choice.id, q.id, { optionId: q.options[0].id });
    } catch {
      // answered in the loop above
    }
  }
  // …and never twice: a second answer would let a learner fish for the right
  // option and queue a session the server would score differently.
  let twice = false;
  try {
    gradeOffline(choice.id, choice.questions[0].id, { optionId: choice.questions[0].options[0].id });
  } catch {
    twice = true;
  }
  check(twice, 'a question cannot be answered twice');

  // The finished session, as it goes into the outbox: raw answers, no score.
  const op = finishedOperation(choice.id) as Record<string, any> | null;
  check(op !== null, 'a finished session yields an outbox operation');
  check(op?.deck_id === deck.id && op?.mode === 'tango_to_imi', 'it names the deck and the exercise');
  check(op?.answers?.length === choice.questions.length, 'one raw answer per question');
  check(
    (op?.answers ?? []).every(
      (answer: any) => typeof answer.vocab_id === 'string' && typeof answer.chosen_meaning === 'string',
    ),
    'each answer is a word id and the meaning picked, as text',
  );
  check(
    !('score' in (op ?? {})) && !('bamboo_awarded' in (op ?? {})),
    'no score is sent — the server re-grades',
  );
  check(typeof op?.completed_at === 'string', 'it carries the time it was finished');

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
  check(exact.bamboo_awarded === 0, 'with no rules (a guest), no bamboo is estimated');
  check(exact.submission === null, 'nothing is filed on the device — that happens on sync');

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

  // The estimate shown while playing must match what the server pays:
  // floored per answer, so a half-right answer at 10 per point shows 5.
  const paid = buildOfflineSession(deck, 'tango_to_reading', 2, 4, { bambooPerPoint: 10 });
  const [p1, p2] = paid.questions;
  const r1 = gradeOffline(paid.id, p1.id, { text: vocabBySurface.get(p1.prompt.surface)?.reading ?? '' });
  const t2 = vocabBySurface.get(p2.prompt.surface)?.reading ?? '';
  const r2 = gradeOffline(paid.id, p2.id, { text: t2.slice(0, -1) });
  check(r1.bamboo_awarded === 10, `a right answer previews 10 bamboo (${r1.bamboo_awarded})`);
  check(r2.bamboo_awarded === 5, `a one-off answer previews 5 (${r2.bamboo_awarded})`);
  const paidOp = finishedOperation(paid.id) as Record<string, any> | null;
  check(paidOp?.local_bamboo === 15, 'the queued session remembers the estimate it showed');
  check(
    paidOp?.answers?.[1]?.text === t2.slice(0, -1),
    'a typed answer is sent exactly as typed, for the server to normalise',
  );

  // An empty answer is no answer, even to a one-kana word — where it is "one
  // edit away" and once previewed half a point the server never paid.
  // (Found by check:sync; pinned here so it cannot come back.)
  const tiny = deck.entries
    .flatMap((entry) => entry.vocab)
    .find((item) => /[一-鿿]/.test(item.surface) && [...item.reading].length === 1 && item.imi);
  if (tiny) {
    const single: DeckDetail = {
      ...deck,
      entries: [{ ...deck.entries[0], vocab: [tiny] }],
    };
    const lone = buildOfflineSession(single, 'tango_to_reading', 1, 4, { bambooPerPoint: 10 });
    const blank = gradeOffline(lone.id, lone.questions[0].id, { text: '' });
    check(
      blank.score === 0 && blank.bamboo_awarded === 0,
      `an empty answer to ${tiny.surface} (${tiny.reading}) scores 0, as on the server`,
    );
  } else {
    check(true, 'no one-kana word in this deck to test the empty answer on');
  }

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
