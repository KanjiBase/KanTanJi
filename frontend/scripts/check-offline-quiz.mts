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

import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { DEFAULT_RULES } from '../src/offline/garden.ts';
import { containsKanji, entryLabel, isKanaEntry, optionalForms } from '../src/offline/kana.ts';
import { payoutRules } from '../src/offline/payout.ts';
import { buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
import {
  meaningsTooClose,
  pickDistractors,
  pickReadingDistractors,
  similarityScore,
  wordType,
} from '../src/offline/similarity.ts';
import type { DeckDetail, VocabItem } from '../src/types/index.ts';

const BASE = (process.argv[2] ?? 'http://localhost:3000').replace(/\/+$/, '');
const API = `${BASE}/api/v1`;

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type FixtureWord = {
  id: string;
  surface: string;
  reading: string;
  meaning: string;
  labels: string[];
  lesson: string | null;
};

function fixtureItem(word: FixtureWord): VocabItem {
  return {
    id: word.id,
    deck_id: '',
    kanji: '',
    tango_raw: word.surface,
    surface: word.surface,
    reading: word.reading,
    segments: [],
    imi: word.meaning,
    labels: word.labels,
  };
}

const hasKanji = (char: string) => /[\u3400-\u4dbf\u4e00-\u9fff]/.test(char);

/** The distractor rule against the cases `smoke_test.py` checks the Python side with. */
function checkSharedFixtures(): void {
  const here = dirname(fileURLToPath(import.meta.url));
  const fixtures = JSON.parse(
    readFileSync(join(here, '..', '..', 'data', 'distractor-fixtures.json'), 'utf8'),
  );
  console.log('--- distractors (shared fixtures) ---');

  const types = fixtures.word_type as { surface: string; labels: string[]; type: string }[];
  const typeMisses = types.filter((c) => wordType(c) !== c.type);
  check(typeMisses.length === 0, `${types.length} word types agree ${JSON.stringify(typeMisses)}`);

  const scores = fixtures.score as { prompt: FixtureWord; candidate: FixtureWord; score: number }[];
  const scoreMisses = scores.filter((c) => {
    const lessons = new Map([
      [c.prompt.id, c.prompt.lesson],
      [c.candidate.id, c.candidate.lesson],
    ]);
    const got = similarityScore(fixtureItem(c.candidate), fixtureItem(c.prompt), (item) =>
      lessons.get(item.id),
    );
    return got !== c.score;
  });
  check(scoreMisses.length === 0, `${scores.length} similarity scores agree`);

  const close = fixtures.too_close as { a: string; b: string; close: boolean }[];
  const closeMisses = close.filter((c) => meaningsTooClose(c.a, c.b) !== c.close);
  check(closeMisses.length === 0, `${close.length} meaning pairs agree ${JSON.stringify(closeMisses)}`);

  const words = fixtures.words as FixtureWord[];
  const items = words.map(fixtureItem);
  const byId = new Map(items.map((item) => [item.id, item]));
  const lessonOf = new Map(words.map((word) => [word.id, word.lesson]));
  for (const pick of fixtures.picks as { prompt: string; count: number; expected: string[] }[]) {
    const prompt = byId.get(pick.prompt)!;
    const got = pickDistractors(prompt, items, pick.count, (item) => item.imi, null, (item) =>
      lessonOf.get(item.id),
    );
    check(
      JSON.stringify(got.map((item) => item.id)) === JSON.stringify(pick.expected),
      `${prompt.surface} -> ${got.map((item) => item.surface).join(', ')}`,
    );
  }
  type ReadingPick = { prompt: string; count: number; right: string[]; expected: string[] };
  for (const pick of fixtures.reading_picks as ReadingPick[]) {
    const prompt = byId.get(pick.prompt)!;
    const got = pickReadingDistractors(prompt, items, pick.count, pick.right, null, (item) =>
      lessonOf.get(item.id),
    );
    check(JSON.stringify(got) === JSON.stringify(pick.expected), `${prompt.surface} read -> ${got.join(', ')}`);
  }
  console.log('');
}

async function main(): Promise<void> {
  checkSharedFixtures();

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

  // Harder options: look-alikes, and never a second right answer.
  const allVocab = deck.entries.flatMap((e) => e.vocab);
  const meaningsOf = new Map<string, string[]>();
  for (const item of allVocab) {
    meaningsOf.set(item.surface, [...(meaningsOf.get(item.surface) ?? []), item.imi]);
  }
  const tuesday = allVocab.find((item) => item.surface === '火曜日');
  if (tuesday) {
    const picked = pickDistractors(tuesday, allVocab, 3, (item) => item.imi);
    const sharing = picked.filter((item) => /[曜日]/.test(item.surface)).length;
    check(
      sharing >= 2,
      `火曜日 gets look-alikes: ${picked.map((i) => `${i.surface} (${i.imi})`).join(', ')}`,
    );
  }

  // Grading: the correct option is the one whose text is the prompt's meaning.
  // By id, not surface: a word listed under two kanji (十分 = じゅうぶん / じっぷん)
  // has two readings, and only its own listing is the answer.
  const vocabById = new Map(deck.entries.flatMap((e) => e.vocab).map((item) => [item.id, item]));
  let gradedCorrect = 0;
  let gradedWrong = 0;
  for (const question of choice.questions) {
    const meaning = vocabById.get(question.prompt.vocab_id)?.imi;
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

  // Built only now: a new session replaces the one above.
  const everything = buildOfflineSession(deck, 'tango_to_imi', 500, 4);
  const clashes = everything.questions.filter((q) => {
    const answers = meaningsOf.get(q.prompt.surface) ?? [];
    const texts = q.options.map((o) => o.text);
    const pairs = texts.flatMap((a, i) => texts.slice(i + 1).map((b) => [a, b]));
    const wrong = texts.filter((text) => !answers.includes(text));
    return (
      wrong.length !== texts.length - 1 ||
      pairs.some(([a, b]) => meaningsTooClose(a, b)) ||
      wrong.some((text) => answers.some((answer) => meaningsTooClose(text, answer)))
    );
  });
  check(
    clashes.length === 0,
    `across all ${everything.questions.length} words: one right meaning, no two alike`,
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

  // Grading the exact reading, one character off, and nonsense. A reading
  // with an optional part, (お)みず, is typed as its full form, おみず.
  const fullReading = (vocabId: string) => optionalForms(vocabById.get(vocabId)?.reading ?? '')[0] ?? '';
  const first = typed.questions[0];
  const truth = fullReading(first.prompt.vocab_id);
  const exact = gradeOffline(typed.id, first.id, { text: truth });
  check(exact.score === 1 && exact.is_correct, `exact reading scores 1 (${first.prompt.surface} = ${truth})`);
  check(exact.expected_text === truth, 'expected_text is revealed after answering');
  check(exact.bamboo_awarded === 0, 'with no rules (a guest), no bamboo is estimated');
  check(exact.submission === null, 'nothing is filed on the device — that happens on sync');

  const second = typed.questions[1];
  const truth2 = fullReading(second.prompt.vocab_id);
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

  // The estimate shown while playing must match what the server pays: right
  // answers in a row multiply, a near miss holds the combo, a mistake costs
  // (`data/practice-payout-fixtures.json` has the rules in full).
  const rules = payoutRules(DEFAULT_RULES);
  const paid = buildOfflineSession(deck, 'tango_to_reading', 5, 4, { payout: rules });
  const readingOf = (q: (typeof paid.questions)[number]) => fullReading(q.prompt.vocab_id);
  const [p1, p2, p3, p4, p5] = paid.questions;
  const r1 = gradeOffline(paid.id, p1.id, { text: readingOf(p1) });
  const r2 = gradeOffline(paid.id, p2.id, { text: readingOf(p2) });
  const r3 = gradeOffline(paid.id, p3.id, { text: readingOf(p3) });
  const t4 = readingOf(p4).slice(0, -1);
  const r4 = gradeOffline(paid.id, p4.id, { text: t4 || 'ぬ' });
  const r5 = gradeOffline(paid.id, p5.id, { text: 'ぬぬぬぬぬぬ' });
  check(r1.bamboo_awarded === 10 && r2.bamboo_awarded === 10, `right answers preview 10 each (${r1.bamboo_awarded}, ${r2.bamboo_awarded})`);
  check(
    r3.bamboo_awarded === 15 && r3.combo === 3 && r3.multiplier === 1.5,
    `the third in a row pays ×1.5 (${r3.bamboo_awarded}, combo ${r3.combo})`,
  );
  check(
    r4.score === 0.5 ? r4.bamboo_awarded === 7 && r4.combo === 3 : true,
    `a one-off answer pays half a point at ×1.5, floored, and holds the combo (${r4.bamboo_awarded})`,
  );
  check(
    // A one-kana reading leaves no near miss to type: then that was a mistake
    // already, and broke the combo — and this second one in a row costs 10.
    r4.score === 0.5
      ? r5.bamboo_awarded === -5 && r5.combo === 0 && r5.combo_broken === true
      : r5.bamboo_awarded === -10 && r5.combo === 0,
    `a mistake costs 5 and breaks the combo (${r5.bamboo_awarded}, broken ${r5.combo_broken})`,
  );
  const paidOp = finishedOperation(paid.id) as Record<string, any> | null;
  const shown = [r1, r2, r3, r4, r5].reduce((total, r) => total + r.bamboo_awarded, 0);
  check(paidOp?.local_bamboo === shown, `the queued session remembers the net it showed (${paidOp?.local_bamboo})`);

  // Mistakes cost only what the session earned: one right answer, then three
  // wrong (10, −5, −10, −15) comes to 0, not −20.
  const bad = buildOfflineSession(deck, 'tango_to_reading', 4, 4, { payout: rules });
  const badAmounts = bad.questions.map(
    (q, i) => gradeOffline(bad.id, q.id, { text: i === 0 ? readingOf(q) : 'ぬぬぬぬぬぬ' }).bamboo_awarded,
  );
  const badOp = finishedOperation(bad.id) as Record<string, any> | null;
  check(
    badAmounts.join(',') === '10,-5,-10,-15' && badOp?.local_bamboo === 0,
    `a bad session queues 0, never a loss (${badAmounts.join(', ')} -> ${badOp?.local_bamboo})`,
  );
  check(
    paidOp?.answers?.[3]?.text === (t4 || 'ぬ'),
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
    const lone = buildOfflineSession(single, 'tango_to_reading', 1, 4, { payout: rules });
    const blank = gradeOffline(lone.id, lone.questions[0].id, { text: '' });
    check(
      blank.score === 0 && blank.bamboo_awarded === -rules.missPenalty,
      `an empty answer to ${tiny.surface} (${tiny.reading}) scores 0 and costs a mistake, as on the server`,
    );
  } else {
    check(true, 'no one-kana word in this deck to test the empty answer on');
  }

  // A word written the same as another entry (十分: じゅっぷん, じゅうぶん). Word →
  // reading shows only the word, so each is right read the other way too, and
  // the result names both readings, the one compared with first.
  const sameSurface = new Map<string, VocabItem[]>();
  for (const item of deck.entries.flatMap((entry) => entry.vocab)) {
    if (!/[一-鿿]/.test(item.surface) || !/^[ぁ-ゖー]+$/.test(item.reading) || !item.imi) continue;
    sameSurface.set(item.surface, [...(sameSurface.get(item.surface) ?? []), item]);
  }
  const homographs = [...sameSurface.values()].filter(
    (items) => new Set(items.map((item) => item.reading)).size > 1,
  );
  const pair = homographs.find((items) => items[0].surface === '十分') ?? homographs[0];
  if (pair) {
    const [one] = pair;
    const two = pair.find((item) => item.reading !== one.reading)!;
    const both: DeckDetail = { ...deck, entries: [{ ...deck.entries[0], vocab: [one, two] }] };
    const asked = buildOfflineSession(both, 'tango_to_reading', 2, 4);
    let right = 0;
    let named = 0;
    for (const question of asked.questions) {
      const own = question.prompt.vocab_id === one.id ? one : two;
      const other = own === one ? two : one;
      const result = gradeOffline(asked.id, question.id, { text: other.reading });
      if (result.score === 1 && result.expected_text === other.reading) right += 1;
      const readings = result.readings ?? [];
      if (
        readings.length === 2 &&
        readings[0].reading === other.reading &&
        readings[0].meaning === other.imi &&
        readings[1].reading === own.reading
      ) {
        named += 1;
      }
    }
    check(
      right === 2,
      `${one.surface}: ${one.reading} and ${two.reading} are each right for the other (${right}/2)`,
    );
    check(named === 2, 'the result names both readings, the one compared with first, with its meaning');
    const alone = buildOfflineSession(
      { ...deck, entries: [{ ...deck.entries[0], vocab: [one] }] },
      'tango_to_reading',
      1,
      4,
    );
    const single = gradeOffline(alone.id, alone.questions[0].id, { text: 'ぬ' });
    check(!single.readings, 'a word with one reading in the deck lists none');

    // Multiple choice: the other word written the same is never a wrong option
    // (its meaning would be right too), for every such word in the deck.
    const allWords = deck.entries.flatMap((entry) => entry.vocab).filter((item) => item.imi && item.surface);
    let clean = 0;
    for (const items of homographs) {
      for (const prompt of items) {
        const picked = pickDistractors(prompt, allWords, 3, (item) => item.imi);
        const answers = items.map((item) => item.imi);
        if (
          picked.every(
            (item) =>
              item.surface !== prompt.surface &&
              answers.every((answer) => !meaningsTooClose(item.imi, answer)),
          )
        ) {
          clean += 1;
        }
      }
    }
    const askedWords = homographs.reduce((total, items) => total + items.length, 0);
    check(
      clean === askedWords,
      `multiple choice never offers the other word written the same (${clean}/${askedWords}: ` +
        `${homographs.map((items) => items[0].surface).join(', ')})`,
    );
  } else {
    check(true, 'no word written the same as another in this deck');
  }

  // ------------------------------------------------------ meaning -> word --
  console.log('\n--- imi_to_tango ---');
  const words = buildOfflineSession(deck, 'imi_to_tango', 10, 4);
  check(words.questions.length === 10 && words.answer_type === 'choice', '10 choice questions');
  check(
    words.questions.every(
      (q) =>
        Boolean(q.prompt.meaning) &&
        q.prompt.surface === '' &&
        q.prompt.reading === '' &&
        q.prompt.segments.length === 0,
    ),
    'the prompt is the meaning alone — the word and its reading are the answer',
  );
  check(
    words.questions.every(
      (q) => q.options.length === 4 && q.options.every((o) => (o.segments ?? []).length > 0),
    ),
    'four word options, each carrying furigana for after the answer',
  );

  const fits = (surface: string, meaning: string) =>
    (meaningsOf.get(surface) ?? []).some((m) => meaningsTooClose(m, meaning));
  let lookAlike = 0;
  let rightWord = 0;
  for (const question of words.questions) {
    const right = question.options.find((o) => fits(o.text, question.prompt.meaning ?? ''))!;
    const others = question.options.filter((o) => o !== right);
    if (others.some((o) => [...o.text].some((c) => hasKanji(c) && right.text.includes(c)))) {
      lookAlike += 1;
    }
    const result = gradeOffline(words.id, question.id, { optionId: right.id });
    if (result.is_correct && result.correct_option_id === right.id) rightWord += 1;
  }
  check(lookAlike >= 6, `most questions offer a word sharing a kanji with the answer (${lookAlike} of 10)`);
  check(rightWord === 10, `the word that means it is graded right (${rightWord} of 10)`);
  const wordsOp = finishedOperation(words.id) as Record<string, any> | null;
  check(wordsOp?.mode === 'imi_to_tango', 'the outbox names the exercise');
  check(
    (wordsOp?.answers ?? []).every(
      (answer: any) => typeof answer.chosen_word === 'string' && answer.chosen_meaning === undefined,
    ),
    'each answer is sent as the word picked',
  );

  const ambiguous = buildOfflineSession(deck, 'imi_to_tango', 500, 4).questions.filter(
    (q) => q.options.filter((o) => fits(o.text, q.prompt.meaning ?? '')).length !== 1,
  );
  check(ambiguous.length === 0, 'across all words: exactly one option means the meaning shown');

  // ---------------------------------------------- meaning -> word, written --
  console.log('\n--- imi_to_reading ---');
  const written = buildOfflineSession(deck, 'imi_to_reading', 12, 4);
  check(written.questions.length === 12 && written.answer_type === 'text', '12 typed questions');
  check(
    written.questions.every(
      (q) => Boolean(q.prompt.meaning) && q.prompt.surface === '' && q.prompt.reading === '',
    ),
    'the prompt is the meaning alone',
  );
  const byVocab = new Map(deck.entries.flatMap((entry) => entry.vocab).map((item) => [item.id, item]));
  const writtenCredits = written.questions.map((question, index) => {
    const item = byVocab.get(question.prompt.vocab_id)!;
    // As a learner would write it: (お)水 is お水 or 水, never with its brackets.
    const reading = optionalForms(item.reading)[0];
    // One kana off: the last one changed (いぬ must not stay いぬ).
    const nearMiss = reading.slice(0, -1) + (reading.endsWith('ぬ') ? 'ね' : 'ぬ');
    const answer = [reading, optionalForms(item.surface)[0], nearMiss][index % 3];
    const result = gradeOffline(written.id, question.id, { text: answer });
    return {
      index,
      credit: result.score,
      word: result.answer_word?.surface === item.surface,
      // A course's word is KanjiBase's: once answered, the result names it.
      kanjibase: Boolean(item.kb_entity_id) && result.kb_entity_id === item.kb_entity_id,
      item,
    };
  });
  check(
    writtenCredits.every(({ index, credit, item }) =>
      index % 3 === 2 ? credit === 0.5 || item.reading.length < 2 : credit === 1,
    ),
    `the reading and the kanji are right, one kana off is half (${writtenCredits.map((c) => c.credit).join(' ')})`,
  );
  check(writtenCredits.every((c) => c.word), 'the answer reveals the word that was asked for');
  check(
    writtenCredits.every((c) => c.kanjibase),
    'and names its KanjiBase word, for the link to it',
  );
  const writtenOp = finishedOperation(written.id) as Record<string, any> | null;
  check(
    writtenOp?.mode === 'imi_to_reading' &&
      (writtenOp?.answers ?? []).every((answer: any) => typeof answer.text === 'string'),
    'each answer is sent as typed',
  );
  check(!('options' in (writtenOp ?? {})), 'a session that takes kana is sent without switches');

  // ----------------------------------- meaning -> word, written, kanji asked --
  console.log('\n--- imi_to_reading, kanji required ---');
  const strict = buildOfflineSession(deck, 'imi_to_reading', 24, 4, { options: { require_kanji: true } });
  const strictCredits = strict.questions.map((question, index) => {
    const item = byVocab.get(question.prompt.vocab_id)!;
    const reading = optionalForms(item.reading)[0];
    const surface = optionalForms(item.surface)[0];
    // Every other one by its kanji, the rest by its reading.
    const result = gradeOffline(strict.id, question.id, { text: index % 2 === 0 ? surface : reading });
    return { index, kanji: containsKanji(item.surface), credit: result.score, shown: result.expected_text ?? '' };
  });
  check(
    strictCredits.some((c) => c.kanji) &&
      strictCredits.every((c) => (c.index % 2 === 0 || !c.kanji ? c.credit === 1 : c.credit === 0)),
    `the kanji are right, the reading of a word with kanji earns nothing (${strictCredits.map((c) => c.credit).join(' ')})`,
  );
  check(
    strictCredits.filter((c) => c.index % 2 === 1 && c.kanji).every((c) => containsKanji(c.shown)),
    `the answer shown is the word as written, with its kanji (${strictCredits.filter((c) => c.index % 2 === 1 && c.kanji && !containsKanji(c.shown)).map((c) => c.shown).join(', ')})`,
  );
  const strictOp = finishedOperation(strict.id) as Record<string, any> | null;
  check(strictOp?.options?.require_kanji === true, 'the session is sent with require_kanji');
  // One kanji off is still half; a one-kana reading of a one-kanji word (め for 目) is not.
  const oneOff = buildOfflineSession(deck, 'imi_to_reading', 500, 4, { options: { require_kanji: true } });
  const long = oneOff.questions.find((q) => {
    const item = byVocab.get(q.prompt.vocab_id)!;
    return [...optionalForms(item.surface)[0]].length >= 2 && containsKanji(optionalForms(item.surface)[0].slice(-1));
  });
  if (long) {
    const surface = optionalForms(byVocab.get(long.prompt.vocab_id)!.surface)[0];
    const typo = surface.slice(0, -1) + (surface.endsWith('日') ? '月' : '日');
    check(gradeOffline(oneOff.id, long.id, { text: typo }).score === 0.5, `one kanji off is half (${typo} for ${surface})`);
  }

  // ------------------------------------------------- words with no kanji --
  console.log('\n--- words with no kanji ---');
  const kanaWords: [string, string][] = [
    ['ちょっと', 'trochu, chvilku'],
    ['すこし', 'trochu'],
    ['とても', 'velmi'],
    ['ここ', 'tady, zde'],
    ['テレビ', 'televize'],
    ['ラジオ', 'rádio'],
    ['カメラ', 'fotoaparát'],
    ['コーヒー', 'káva'],
  ];
  const kanaSet = new Set(kanaWords.map(([surface]) => surface));
  // The real deck may hold kana words of its own (anchored under a kanji, from
  // KanjiBase), so "kana" is tested by script, not by membership in this list.
  const kanaMeanings = new Set(
    [...deck.entries.flatMap((entry) => entry.vocab), ...kanaWords.map(([surface, imi]) => ({ surface, imi }))]
      .filter((word) => !containsKanji(word.surface))
      .map((word) => word.imi),
  );
  const withKana: DeckDetail = {
    ...deck,
    entries: [
      // Part of a long course, so that 600 questions ask every word.
      ...deck.entries.slice(0, 40),
      {
        kanji: '',
        kunyomi: [],
        onyomi: [],
        kana: true,
        vocab: kanaWords.map(([surface, meaning], index) => ({
          id: `kana-${index}`,
          deck_id: deck.id,
          kanji: '',
          tango_raw: surface,
          surface,
          reading: surface,
          segments: [{ text: surface, ruby: null }],
          imi: meaning,
          labels: [],
        })),
      },
    ],
  };
  check(
    entryLabel(withKana.entries[withKana.entries.length - 1]) === 'かな' && entryLabel(deck.entries[0]) === deck.entries[0].kanji,
    'the kana section is shown as かな',
  );
  check(
    isKanaEntry(withKana.entries[withKana.entries.length - 1]) &&
      isKanaEntry({ kanji: '' }) &&
      !isKanaEntry(deck.entries[0]),
    'the kana section is recognised, also in a deck cached before the flag existed',
  );
  // Every kana word, many draws with the jitter on: the look-alikes are kana.
  const kanaPool = withKana.entries.flatMap((entry) => entry.vocab);
  const kanaItems = kanaPool.filter((item) => kanaSet.has(item.surface));
  const allKana = kanaItems.every((item) =>
    Array.from({ length: 30 }).every(() =>
      pickDistractors(item, kanaPool, 3, (word) => word.imi).every((word) => !containsKanji(word.surface)),
    ),
  );
  check(allKana, `every look-alike of a kana word is kana (${kanaItems.length} words, 30 draws each)`);
  const isKanaPrompt = (q: { prompt: { vocab_id: string } }) => q.prompt.vocab_id.startsWith('kana-');
  const kanaChoice = buildOfflineSession(withKana, 'imi_to_tango', 600, 4).questions.filter(isKanaPrompt);
  check(
    kanaChoice.length === kanaWords.length && kanaChoice.every((q) => q.options.every((o) => !containsKanji(o.text))),
    `pick the word asks every kana word, with kana options (${kanaChoice.length})`,
  );
  const kanaMeaning = buildOfflineSession(withKana, 'tango_to_imi', 600, 4).questions.filter(isKanaPrompt);
  check(
    kanaMeaning.length === kanaWords.length && kanaMeaning.every((q) => q.options.every((o) => kanaMeanings.has(o.text))),
    'word → meaning: a kana word is offered the meanings of kana words',
  );
  check(
    buildOfflineSession(withKana, 'tango_to_reading', 600, 4).questions.every(
      (q) => !kanaSet.has(q.prompt.surface),
    ),
    'word → reading never asks a kana word (its answer would be on screen)',
  );
  const kanaWritten = buildOfflineSession(withKana, 'imi_to_reading', 600, 4);
  const chotto = kanaWritten.questions.find((q) => q.prompt.meaning === 'trochu, chvilku')!;
  const terebi = kanaWritten.questions.find((q) => q.prompt.meaning === 'televize')!;
  check(gradeOffline(kanaWritten.id, chotto.id, { text: 'すこし' }).score === 1, 'a synonym is right (すこし for ちょっと)');
  // The other script is a mistake: テレビ must be typed in katakana.
  const wrongScript = gradeOffline(kanaWritten.id, terebi.id, { text: 'てれび' });
  check(wrongScript.score === 0 && wrongScript.expected_text === 'テレビ', 'テレビ typed in hiragana is wrong');
  const again = buildOfflineSession(withKana, 'imi_to_reading', 600, 4);
  const terebiAgain = again.questions.find((q) => q.prompt.meaning === 'televize')!;
  check(gradeOffline(again.id, terebiAgain.id, { text: 'テレビ' }).score === 1, 'テレビ typed in katakana is right');
  // Asking for kanji changes nothing for a word written without them.
  const kanaStrict = buildOfflineSession(withKana, 'imi_to_reading', 600, 4, { options: { require_kanji: true } });
  const chottoStrict = kanaStrict.questions.find((q) => q.prompt.meaning === 'trochu, chvilku')!;
  const sukoshiStrict = kanaStrict.questions.find((q) => q.prompt.meaning === 'trochu')!;
  check(
    gradeOffline(kanaStrict.id, chottoStrict.id, { text: 'ちょっと' }).score === 1 &&
      gradeOffline(kanaStrict.id, sukoshiStrict.id, { text: 'ちょっと' }).score === 1,
    'with kanji asked for, a kana word and its synonym are still right in kana',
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
