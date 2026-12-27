import type { VocabItem } from '../types';
import { diffReadings, isKanji, isTypableReading, normaliseReading, optionalForms, toHiragana } from './kana';

/**
 * How alike two words are, so the wrong options look like the right one.
 *
 * Port of `backend/app/exercises/similarity.py` — keep the two in
 * step; `data/distractor-fixtures.json` holds cases both sides check. Random
 * distractors made a question easy (the options differed too much to need
 * reading the word), so candidates are scored by how easily they could be
 * mistaken for the word asked about. A shared kanji counts most (火曜日 among
 * 月曜日, 水曜日, 木曜日); a word with no kanji (テレビ) gets words written the same
 * way, so the script does not give the answer away.
 *
 * A distractor must never be a second right answer, so meanings that say
 * (nearly) the same thing, or share one of their senses, are never offered
 * together.
 */

export type WordType = 'verb' | 'i_adjective' | 'na_adjective' | 'noun';
export type Script = 'kanji' | 'katakana' | 'kana';

const SHARED_KANJI = 3;
/**
 * Both written with kanji, or both without: more than every signal below
 * together, jitter included (1 + 2 + 1 + 1 + 0.5 + 1), so a word written in
 * kana is always offered kana look-alikes while there are any.
 */
const SAME_SCRIPT = 6;
/** Without kanji, the same kana: katakana with katakana (テレビ, ラジオ). */
const SAME_KANA = 1;
const SAME_TYPE = 2;
const SAME_LENGTH = 1;
const CLOSE_READING = 1;
const CLOSE_READING_DISTANCE = 2;
const SAME_LESSON = 0.5;
/** Random noise added to every score, so near-equal candidates take turns. */
const JITTER = 1;

/** Kana a verb's dictionary form ends in (the u-row). */
const VERB_ENDINGS = new Set('うくぐすつぬぶむる');
const VERB_LABELS = new Set(['ichidan', 'godan', 'tadoushi', 'jidoushi']);

/** Words that carry no meaning of their own in a gloss ("to go out" / "to go in"). */
const STOPWORDS = new Set(['to', 'a', 'an', 'the', 'of', 'se', 'si']);
/** A note in a gloss, not its meaning: "(formálně)", "[uči]", "(ze stanice, nádraží)". */
const NOTE = /\([^()]*\)|\[[^[\]]*\]/g;
/** Where a gloss lists its senses: "brzy, brzký; rychlý". */
const SENSE_SPLIT = /[,;]/;
/**
 * Glosses sharing more than this share of their words (notes left out) count
 * as the same meaning. Exactly half is still two meanings ("student prvního
 * ročníku" / "student druhého ročníku").
 */
const CLOSE_MEANING_OVERLAP = 0.5;

/** Characters, not UTF-16 units — so rare kanji count once, as in Python. */
function chars(text: string): string[] {
  return Array.from(text);
}

/** What kind of word it is: from its KanjiBase labels, else from its ending. */
export function wordType(item: Pick<VocabItem, 'surface' | 'labels'>): WordType {
  const labels = new Set(item.labels ?? []);
  if ([...labels].some((label) => VERB_LABELS.has(label))) return 'verb';
  if (labels.has('i')) return 'i_adjective';
  if (labels.has('na')) return 'na_adjective';
  if (labels.has('meishi') || labels.has('suru')) return 'noun';

  const surface = chars(item.surface);
  if (surface.length >= 2 && surface.some(isKanji)) {
    const last = surface[surface.length - 1];
    if (last === 'い') return 'i_adjective';
    if (VERB_ENDINGS.has(last)) return 'verb';
  }
  return 'noun';
}

/**
 * How the word is written: with kanji, all in katakana (a loanword: テレビ), or
 * in kana. A word mixing the two kana counts as kana.
 */
export function script(item: Pick<VocabItem, 'surface'>): Script {
  const surface = chars(item.surface);
  if (surface.some(isKanji)) return 'kanji';
  const hasKatakana = toHiragana(item.surface) !== item.surface;
  const hasHiragana = surface.some((char) => char >= 'ぁ' && char <= 'ゖ');
  return hasKatakana && !hasHiragana ? 'katakana' : 'kana';
}

export type LessonOf = (item: VocabItem) => string | null | undefined;

const noLessons: LessonOf = () => null;

/** How easily `candidate` could be mistaken for `prompt`. Higher = closer. */
export function similarityScore(
  candidate: VocabItem,
  prompt: VocabItem,
  lessonOf: LessonOf = noLessons,
): number {
  const promptKanji = new Set(chars(prompt.surface).filter(isKanji));
  const candidateChars = new Set(chars(candidate.surface));
  let shared = 0;
  for (const char of promptKanji) if (candidateChars.has(char)) shared += 1;

  let total = SHARED_KANJI * shared;
  const candidateScript = script(candidate);
  const promptScript = script(prompt);
  if ((candidateScript === 'kanji') === (promptScript === 'kanji')) {
    total += SAME_SCRIPT;
    if (promptScript !== 'kanji' && candidateScript === promptScript) total += SAME_KANA;
  }
  if (wordType(candidate) === wordType(prompt)) total += SAME_TYPE;
  if (chars(candidate.surface).length === chars(prompt.surface).length) total += SAME_LENGTH;
  if (candidate.reading && prompt.reading) {
    if (diffReadings(candidate.reading, prompt.reading).distance <= CLOSE_READING_DISTANCE) {
      total += CLOSE_READING;
    }
  }
  const lesson = lessonOf(prompt);
  if (lesson != null && lessonOf(candidate) === lesson) total += SAME_LESSON;
  return total;
}

/** Key under which two meanings are the same: case and spacing ignored. */
export function normaliseMeaning(meaning: string): string {
  return meaning.toLowerCase().split(/\s+/).filter(Boolean).join(' ');
}

function tokens(meaning: string): Set<string> {
  const words = meaning.toLowerCase().normalize('NFC').match(/[\p{L}\p{N}]+/gu) ?? [];
  const meaningful = words.filter((word) => !STOPWORDS.has(word));
  return new Set(meaningful.length > 0 ? meaningful : words);
}

/**
 * The gloss without its notes in () and [], nested ones too: "starší bratr
 * [uči]" → "starší bratr". A gloss that is nothing but notes is kept as it is.
 */
function withoutNotes(meaning: string): string {
  let text = meaning;
  let previous: string | null = null;
  while (text !== previous) {
    previous = text;
    text = text.replace(NOTE, ' ');
  }
  text = text.replace(/[～~]/g, ' ').split(/\s+/).filter(Boolean).join(' ');
  return text || meaning;
}

/**
 * The senses a gloss lists, notes left out: "brzy, brzký; rychlý" → three. The
 * notes go first, so a comma inside one, "(ze stanice, nádraží)", splits no sense.
 */
function senses(meaning: string): Set<string> {
  return new Set(
    withoutNotes(meaning)
      .split(SENSE_SPLIT)
      .filter((sense) => sense.trim())
      .map(normaliseMeaning),
  );
}

function overlap(a: Set<string>, b: Set<string>): number {
  let common = 0;
  for (const word of a) if (b.has(word)) common += 1;
  return common;
}

/**
 * Whether two meanings say (nearly) the same thing — then a question offering
 * both would have two right answers: the same word under two kanji ("silný
 * déšť" / "liják, silný déšť"), or two near-synonyms sharing a sense ("účel,
 * cíl" / "cíl, záměr").
 *
 * Notes neither tell meanings apart ("starší bratr [uči]" / "starší bratr
 * [soto]" are one) nor make them alike ("západní východ (ze stanice,
 * nádraží)" / "jižní východ (ze stanice, nádraží)" are two).
 */
export function meaningsTooClose(a: string, b: string): boolean {
  if (normaliseMeaning(a) === normaliseMeaning(b)) return true;
  const sa = senses(a);
  for (const sense of senses(b)) if (sa.has(sense)) return true;
  const ta = tokens(a);
  const tb = tokens(b);
  if (ta.size === 0 || tb.size === 0) return false;
  const common = overlap(ta, tb);
  if (common === ta.size || common === tb.size) return true;
  const ca = tokens(withoutNotes(a));
  const cb = tokens(withoutNotes(b));
  const shared = overlap(ca, cb);
  return shared / (ca.size + cb.size - shared) > CLOSE_MEANING_OVERLAP;
}

/**
 * The `count` words in `pool` most easily mistaken for `prompt`.
 *
 * Never the word itself (by surface: the same word may be listed under each
 * of its kanji), never a word meaning (nearly) the same, and never two
 * distractors that look or mean alike. `random = null` turns the jitter off,
 * which the shared fixtures use.
 *
 * "Meaning the same" looks at every listing of a word: 大雨 may be listed once
 * as "silný déšť" and once as "liják" — either listing makes it a right answer
 * to "silný déšť", and either meaning of the prompt word is right.
 */
export function pickDistractors(
  prompt: VocabItem,
  pool: VocabItem[],
  count: number,
  meaning: (item: VocabItem) => string,
  random: (() => number) | null = Math.random,
  lessonOf: LessonOf = noLessons,
): VocabItem[] {
  const answers = [
    meaning(prompt),
    ...pool.filter((item) => item.surface === prompt.surface).map(meaning),
  ];
  const taken = new Set([prompt.surface]);
  for (const item of pool) {
    if (answers.some((answer) => meaningsTooClose(meaning(item), answer))) taken.add(item.surface);
  }
  const ranked = pool
    .filter((item) => !taken.has(item.surface))
    .map((item) => ({
      item,
      score: similarityScore(item, prompt, lessonOf) + (random ? random() * JITTER : 0),
    }))
    .sort((a, b) => b.score - a.score);

  const picked: VocabItem[] = [];
  for (const { item } of ranked) {
    if (picked.length >= count) break;
    const clashes = picked.some(
      (other) =>
        other.surface === item.surface || meaningsTooClose(meaning(other), meaning(item)),
    );
    if (!clashes) picked.push(item);
  }
  return picked;
}

/**
 * The `count` readings in `pool` most easily mistaken for `prompt`'s: the
 * nearest in sound first — one kana, a long vowel or a dakuten away (おばさん
 * for おばあさん) — then those of the words most alike. Never one of `right`,
 * every reading the word may be read as, and each reading once. Only readings
 * a learner could type, shown with their optional part. `random = null` turns
 * the jitter off, which the shared fixtures use.
 */
export function pickReadingDistractors(
  prompt: VocabItem,
  pool: VocabItem[],
  count: number,
  right: string[],
  random: (() => number) | null = Math.random,
  lessonOf: LessonOf = noLessons,
): string[] {
  const target = optionalForms(prompt.reading)[0];
  const ranked = pool
    .filter((item) => isTypableReading(item.reading))
    .map((item) => ({
      reading: item.reading,
      distance: diffReadings(optionalForms(item.reading)[0], target).distance,
      score: similarityScore(item, prompt, lessonOf) + (random ? random() * JITTER : 0),
    }))
    .sort((a, b) => a.distance - b.distance || b.score - a.score);
  const taken = new Set(right.flatMap(optionalForms).map(normaliseReading));
  const picked: string[] = [];
  for (const { reading } of ranked) {
    if (picked.length >= count) break;
    const forms = optionalForms(reading).map(normaliseReading);
    if (forms.some((form) => taken.has(form))) continue;
    forms.forEach((form) => taken.add(form));
    picked.push(optionalForms(reading)[0]);
  }
  return picked;
}
