/**
 * Checks the TypeScript grading port against the shared fixtures.
 *
 * The same rules live in `backend/app/services/kana.py` and in
 * `frontend/src/offline/kana.ts`, because practice has to run offline. This
 * script and `backend/smoke_test.py` read the *same* fixture file, so the two
 * implementations cannot quietly drift apart.
 *
 *   npm run check:grading
 *
 * The `.mts` extension forces ESM without needing `"type": "module"` in
 * package.json, which would change how Metro resolves the app itself.
 *
 * (Node 22.13+ is already required by Expo SDK 57, so this needs no extra
 * dependency. `kana.ts` has only a type-only import, which strip-types erases,
 * so it runs standalone.)
 */

import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  creditFor,
  diffReadings,
  gradeAgainstForms,
  isTypableReading,
  normaliseReading,
  optionalForms,
} from '../src/offline/kana.ts';
import { meaningOf } from '../src/lib/meaning.ts';
import { romajiToKana } from '../src/lib/romaji.ts';
import { readingsShown, wordReadingAnswers, wordReadings } from '../src/offline/readings.ts';
import type { VocabItem } from '../src/types/index.ts';

type Fixture = {
  typed: string;
  expected: string;
  distance: number;
  credit: number;
  why: string;
};

const here = dirname(fileURLToPath(import.meta.url));
const fixturePath = join(here, '..', '..', 'data', 'grading-fixtures.json');
const {
  cases,
  optional,
  optional_grading: optionalGrading,
  homograph_words: homographWords,
  homographs,
} = JSON.parse(readFileSync(fixturePath, 'utf8')) as {
  cases: Fixture[];
  optional: { text: string; forms: string[]; typable: boolean; why: string }[];
  optional_grading: { typed: string; reading: string; credit: number; compared: string; why: string }[];
  homograph_words: { id: string; surface: string; reading: string; meaning: string }[];
  homographs: {
    prompt: string;
    typed: string;
    model: string;
    accepted: string[];
    credit: number;
    compared: string;
    shown: string[];
    why: string;
  }[];
};

let failures = 0;

console.log(`--- grading port vs ${cases.length} shared fixtures ---`);
for (const fixture of cases) {
  const normalised = normaliseReading(fixture.typed);
  const { distance, cells } = diffReadings(normalised, fixture.expected);
  const credit = creditFor(distance);

  const ok = distance === fixture.distance && credit === fixture.credit;
  if (!ok) failures += 1;

  const marks = cells.map((cell) => (cell.status === 'match' ? '○' : '✗')).join('');
  console.log(
    `${ok ? '  ok  ' : '  FAIL'} ${fixture.typed.padEnd(14)} vs ${fixture.expected.padEnd(10)} ` +
      `distance=${distance} credit=${credit} ${marks}   (${fixture.why})`,
  );
  if (!ok) {
    console.log(`        expected distance=${fixture.distance} credit=${fixture.credit}`);
  }
}

// The alignment matters as much as the number: it is what highlights the wrong
// characters, so check it reconstructs both strings.
for (const fixture of cases) {
  const normalised = normaliseReading(fixture.typed);
  const { cells } = diffReadings(normalised, fixture.expected);
  const rebuiltActual = cells.map((c) => c.actual ?? '').join('');
  const rebuiltExpected = cells.map((c) => c.expected ?? '').join('');
  if (rebuiltActual !== normalised || rebuiltExpected !== fixture.expected) {
    failures += 1;
    console.log(
      `  FAIL alignment does not reconstruct: ${rebuiltActual!}/${rebuiltExpected} ` +
        `!= ${normalised}/${fixture.expected}`,
    );
  }
}

// A word with an optional part, (お)みず: both forms, and both right. The
// device grades a reading exactly as `[expectedText, ...acceptedForms]`, which
// the generators build from `optionalForms` — the same list as here.
console.log(`\n--- optional parts: ${optional.length} words, ${optionalGrading.length} answers ---`);
for (const fixture of optional) {
  const forms = optionalForms(fixture.text);
  const typable = isTypableReading(fixture.text);
  const ok = JSON.stringify(forms) === JSON.stringify(fixture.forms) && typable === fixture.typable;
  if (!ok) failures += 1;
  console.log(`${ok ? '  ok  ' : '  FAIL'} ${fixture.text.padEnd(12)} → ${forms.join(' / ')}  typable=${typable}   (${fixture.why})`);
}
for (const fixture of optionalGrading) {
  const graded = gradeAgainstForms(fixture.typed, optionalForms(fixture.reading));
  const ok = graded.credit === fixture.credit && graded.comparedWith === fixture.compared;
  if (!ok) failures += 1;
  console.log(
    `${ok ? '  ok  ' : '  FAIL'} ${fixture.typed.padEnd(8)} for ${fixture.reading.padEnd(10)} ` +
      `credit=${graded.credit} shown=${graded.comparedWith}   (${fixture.why})`,
  );
}

// A word written the same as another entry (十分: じゅっぷん, じゅうぶん): right
// read either way in word → reading. The device grades it exactly as
// `[expectedText, ...acceptedForms]`, which `tangoToReading` builds with
// `wordReadingAnswers` — the same calls as here.
const deckWords: VocabItem[] = homographWords.map((word) => ({
  id: word.id,
  deck_id: '',
  kanji: '',
  tango_raw: word.surface,
  surface: word.surface,
  reading: word.reading,
  segments: [],
  imi: word.meaning,
  labels: [],
}));
console.log(`\n--- words written the same: ${homographs.length} answers ---`);
for (const fixture of homographs) {
  const prompt = deckWords.find((word) => word.id === fixture.prompt)!;
  const readings = wordReadings(prompt, deckWords, (word) => word.imi);
  const { model, accepted } = wordReadingAnswers(readings);
  const graded = gradeAgainstForms(fixture.typed, [model, ...accepted]);
  const shown = readingsShown(readings, graded.comparedWith).map((item) => item.reading);
  const ok =
    model === fixture.model &&
    JSON.stringify(accepted) === JSON.stringify(fixture.accepted) &&
    graded.credit === fixture.credit &&
    graded.comparedWith === fixture.compared &&
    JSON.stringify(shown) === JSON.stringify(fixture.shown);
  if (!ok) failures += 1;
  console.log(
    `${ok ? '  ok  ' : '  FAIL'} ${fixture.typed.padEnd(8)} for ${prompt.surface} ${prompt.reading.padEnd(8)} ` +
      `credit=${graded.credit} compared=${graded.comparedWith} shown=${shown.join(' / ')}   (${fixture.why})`,
  );
  if (!ok) console.log(`        model=${model} accepted=${accepted.join(',')}`);
}

// The answer box: grading tells katakana from hiragana, so a learner without a
// Japanese keyboard writes katakana in capitals. Device-only, so no shared file.
const ROMAJI: [string, boolean, string][] = [
  ['terebi', true, 'てれび'],
  ['TEREBI', true, 'テレビ'],
  ['KO-HI-', true, 'コーヒー'],
  ['GAKKOU', true, 'ガッコウ'],
  ['SHINBUN', true, 'シンブン'],
  ["KIN'EN", true, 'キンエン'],
  ['KONNICHIWA', true, 'コンニチワ'],
  ['terebiKAMERA', true, 'てれびカメラ'],
  ['Te', true, 'て'], // only a syllable all in capitals
  ['T', false, 'T'], // still waiting: kept as typed, case and all
  ['テT', false, 'テT'],
  ['テTE', false, 'テテ'],
  ['N', false, 'N'],
  ['N', true, 'ン'],
  ['n', true, 'ん'],
  ['がっこう', true, 'がっこう'], // kana typed directly passes through
  // n doubled to force ん, as with an IME: the second n is part of the same ん.
  ['sennsei', true, 'せんせい'],
  ['せんns', false, 'せんs'], // the box shows せんn after "senn", then "s" is typed
  ['kinn', true, 'きん'],
  ['きんn', false, 'きんn'], // could still be きんな
  ['konnichiwa', true, 'こんにちわ'],
  ['minna', true, 'みんな'],
  ['konnnichiwa', true, 'こんにちわ'],
  ["kin'en", true, 'きんえん'],
];
console.log(`\n--- answer box: ${ROMAJI.length} romaji cases ---`);
for (const [typed, final, want] of ROMAJI) {
  const got = romajiToKana(typed, { final });
  const ok = got === want;
  if (!ok) failures += 1;
  console.log(`${ok ? '  ok  ' : '  FAIL'} ${typed.padEnd(14)} ${final ? 'final ' : 'typing'} → ${got}${ok ? '' : `  (want ${want})`}`);
}

type MeaningCase = {
  name: string;
  library: boolean;
  imi: string;
  meanings: Record<string, string>;
  language: string | null;
  meaning: string;
};
const MEANINGS: { cases: MeaningCase[] } = JSON.parse(
  readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'data', 'meaning-fixtures.json'), 'utf8'),
);
console.log('\n--- meanings per language (shared fixtures) ---');
for (const item of MEANINGS.cases) {
  const got = meaningOf(item, item.language);
  const ok = got === item.meaning;
  if (!ok) failures += 1;
  console.log(`${ok ? '  ok  ' : '  FAIL'} ${item.name}${ok ? '' : `: ${got} (want ${item.meaning})`}`);
}

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log('\nOK');
