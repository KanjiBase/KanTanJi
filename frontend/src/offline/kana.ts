import type { DiffCell } from '../types';

/**
 * Port of `backend/app/services/kana.py`.
 *
 * These rules now exist in two languages, which is a real maintenance hazard.
 * `data/grading-fixtures.json` is shared by the Python smoke test and
 * `frontend/scripts/check-grading.ts` precisely so a divergence shows up as a
 * failing check rather than as a wrong grade in front of a student.
 *
 * If you change anything here, change `kana.py` too — and add a fixture case
 * covering whatever prompted the change.
 */

const KATAKANA_START = 0x30a1;
const KATAKANA_END = 0x30f6;
const KANA_OFFSET = 0x60; // katakana code point minus hiragana code point

/** Hiragana plus the long-vowel mark, which appears in loanword readings. */
const TYPABLE = /^[ぁ-ゖー]+$/;
/** An optional part in brackets, ASCII or full-width: the (お) of (お)みず. */
const OPTIONAL = /[(（]([^()（）]*)[)）]/;
const OPTIONAL_ALL = new RegExp(OPTIONAL.source, 'g');
const KANJI = /[㐀-䶿一-鿿豈-﫿]/;

/** Characters dropped before comparing: separators and both kinds of space. */
const IGNORED = /[・･\s　-]/g;

export function toHiragana(text: string): string {
  let out = '';
  for (const char of text) {
    const code = char.codePointAt(0) ?? 0;
    out +=
      code >= KATAKANA_START && code <= KATAKANA_END
        ? String.fromCodePoint(code - KANA_OFFSET)
        : char;
  }
  return out;
}

/**
 * Folds a typed answer into the form used for comparison: width, case, spaces
 * and separators — not the script. Katakana stays katakana, so writing a word
 * in the other kana is a mistake.
 */
export function normaliseReading(text: string): string {
  const folded = text.normalize('NFKC').trim().toLowerCase();
  return folded.replace(IGNORED, '');
}

/**
 * A word with an optional part in brackets, the two ways it is said:
 * `(お)みず` is `['おみず', 'みず']`, with the part first, then without.
 * `(お)水` likewise gives `['お水', '水']`. Anything else is itself alone.
 */
export function optionalForms(text: string): string[] {
  if (!OPTIONAL.test(text)) return [text];
  const forms = [text.replace(OPTIONAL_ALL, '$1'), text.replace(OPTIONAL_ALL, '')];
  return [...new Set(forms)].filter((form) => form.length > 0);
}

/**
 * True when a reading consists purely of kana a learner can type. A reading
 * with an optional part, `(お)みず`, counts when both its forms do: either is
 * then a right answer (see `optionalForms`).
 */
export function isTypableReading(reading: string): boolean {
  return reading.length > 0 && optionalForms(reading).every((form) => TYPABLE.test(form));
}

export function containsKanji(text: string): boolean {
  return KANJI.test(text);
}

export function isKanji(char: string): boolean {
  return char.length > 0 && KANJI.test(char[0]);
}

export type DiffResult = {
  distance: number;
  cells: DiffCell[];
};

/**
 * Levenshtein distance plus the alignment that produced it.
 *
 * Edit distance rather than a position-by-position comparison, so that a single
 * *missing* or *extra* kana counts as "one character off" — which is what a
 * learner expects. The alignment is what lets the UI highlight exactly which
 * characters were wrong.
 */
export function diffReadings(actual: string, expected: string): DiffResult {
  const rows = actual.length;
  const cols = expected.length;

  const distances: number[][] = Array.from({ length: rows + 1 }, () =>
    new Array<number>(cols + 1).fill(0),
  );
  for (let i = 0; i <= rows; i += 1) distances[i][0] = i;
  for (let j = 0; j <= cols; j += 1) distances[0][j] = j;

  for (let i = 1; i <= rows; i += 1) {
    for (let j = 1; j <= cols; j += 1) {
      const cost = actual[i - 1] === expected[j - 1] ? 0 : 1;
      distances[i][j] = Math.min(
        distances[i - 1][j] + 1, // extra character in the answer
        distances[i][j - 1] + 1, // missing character
        distances[i - 1][j - 1] + cost,
      );
    }
  }

  const cells: DiffCell[] = [];
  let i = rows;
  let j = cols;
  while (i > 0 || j > 0) {
    if (
      i > 0 &&
      j > 0 &&
      actual[i - 1] === expected[j - 1] &&
      distances[i][j] === distances[i - 1][j - 1]
    ) {
      cells.push({ status: 'match', expected: expected[j - 1], actual: actual[i - 1] });
      i -= 1;
      j -= 1;
    } else if (i > 0 && j > 0 && distances[i][j] === distances[i - 1][j - 1] + 1) {
      cells.push({ status: 'substitution', expected: expected[j - 1], actual: actual[i - 1] });
      i -= 1;
      j -= 1;
    } else if (i > 0 && distances[i][j] === distances[i - 1][j] + 1) {
      cells.push({ status: 'extra', expected: null, actual: actual[i - 1] });
      i -= 1;
    } else {
      cells.push({ status: 'missing', expected: expected[j - 1], actual: null });
      j -= 1;
    }
  }

  cells.reverse();
  return { distance: distances[rows][cols], cells };
}

export const FULL_CREDIT = 1.0;
export const PARTIAL_CREDIT = 0.5;

/** 1 when exact, ½ when one character off, 0 otherwise. */
export function creditFor(distance: number): number {
  if (distance === 0) return FULL_CREDIT;
  if (distance === 1) return PARTIAL_CREDIT;
  return 0;
}

/**
 * True when a learner can type the reading: hiragana, or katakana (テレビ),
 * which the answer box writes for romaji typed in capitals (TEREBI).
 */
export function isTypableWord(reading: string): boolean {
  return isTypableReading(toHiragana(reading));
}

export type TypedGrade = {
  credit: number;
  /** The accepted form the answer was compared with, to show as the answer. */
  comparedWith: string;
  cells: DiffCell[];
};

/**
 * Grades a typed answer against several accepted forms: an exact match with
 * any is full credit, otherwise the nearest decides (½ for one character off).
 * The plain-text half of `grade_typed` in
 * `backend/app/services/answer_matching.py` — the forms are tried in the same
 * order, so the same one is shown as the answer.
 */
export function gradeAgainstForms(typed: string, forms: string[]): TypedGrade {
  const answer = normaliseReading(typed);
  let best: { distance: number; cells: DiffCell[]; form: string } | null = null;
  for (const form of forms) {
    const { distance, cells } = diffReadings(answer, normaliseReading(form));
    if (best === null || distance < best.distance) best = { distance, cells, form };
    if (distance === 0) break;
  }
  if (best === null) return { credit: 0, comparedWith: '', cells: [] };
  return { credit: creditFor(best.distance), comparedWith: best.form, cells: best.cells };
}

/**
 * The deck's kana section: its words written without kanji. By the server's
 * flag, or by the empty kanji a copy saved before the flag existed carries.
 */
export function isKanaEntry(entry: { kanji: string; kana?: boolean }): boolean {
  return entry.kana ?? entry.kanji === '';
}

/** How an entry is named on screen: the kanji, or かな for the kana section. */
export function entryLabel(entry: { kanji: string; kana?: boolean }): string {
  return isKanaEntry(entry) ? 'かな' : entry.kanji;
}
