import { wordLesson } from '../lib/lessons';
import { matchesTags } from '../lib/tags';
import { meaningOf } from '../lib/meaning';
import type { DeckDetail, QuizOption, QuizQuestion, RubySegment, VocabItem } from '../types';
import { containsKanji, isTypableReading, isTypableWord, optionalForms } from './kana';
import { wordReadingAnswers, wordReadings, type WordReading } from './readings';
import { meaningsTooClose, pickDistractors, type LessonOf } from './similarity';

/**
 * Port of `backend/app/services/generators/`.
 *
 * Mirrors `tango_to_imi.py`, `imi_to_tango.py`, `tango_to_reading.py` and
 * `imi_to_reading.py`. Keep
 * the two in step — in particular how distractors are chosen (`similarity.ts`),
 * which is also what stops one from accidentally being a second right answer.
 */

/** The answer the client must not show until the question has been answered. */
export type AnswerKey = {
  questionId: string;
  /** The word asked about. What the server re-grades the answer against. */
  vocabId: string;
  answerType: 'choice' | 'text';
  correctOptionId: string | null;
  expectedText: string | null;
  /**
   * Typed answers that are right besides `expectedText`: a word's form without
   * its optional part (みず for (お)みず), and for meaning → word, written,
   * its kanji and synonyms.
   */
  acceptedForms?: string[];
  /**
   * Word → reading, for a word written the same as another entry of the deck
   * (十分: じゅっぷん, じゅうぶん): every reading, the word's own first. All are
   * right (their forms are in `acceptedForms`), and all are shown once it is
   * answered (`readings.ts`).
   */
  readings?: WordReading[];
  /** Meaning prompts: the word asked for, to show once it is answered. */
  word?: { surface: string; reading: string; segments: RubySegment[] };
  /**
   * Meaning → word, written, with kanji asked for and a word that has them:
   * an answer typed without kanji earns nothing unless it is an accepted form.
   */
  kanjiOnly?: boolean;
  points: number;
};

export type GeneratedOffline = {
  questions: QuizQuestion[];
  keys: Map<string, AnswerKey>;
};

let counter = 0;
function newId(): string {
  counter += 1;
  return `off-${Date.now().toString(36)}-${counter.toString(36)}`;
}

function shuffle<T>(items: T[]): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** `k` distinct items, or all of them when there are fewer. */
function sample<T>(items: T[], k: number): T[] {
  return shuffle(items).slice(0, Math.max(0, Math.min(k, items.length)));
}

/** Which part of a deck an exercise draws from, and in which language. */
export type PoolOptions = {
  /** Course decks: only these lessons. Empty or missing = all of them. */
  lessonKeys?: string[] | null;
  /** Only words up to this importance level. Missing = every word. */
  maxLevel?: number | null;
  /** The language meanings are shown (and distinguished) in. */
  language?: string | null;
  /** Only words with at least one of these tags. Empty or missing = any word. */
  labels?: string[] | null;
};

/**
 * The words an exercise may ask about.
 *
 * Mirrors `Deck.vocab_in` + `usable_vocab` on the server exactly, because the
 * server re-grades a synced session against the same pool: a word outside it
 * makes the whole session unacceptable.
 */
export function deckVocab(deck: DeckDetail, pool: PoolOptions = {}): VocabItem[] {
  const wanted = pool.lessonKeys && pool.lessonKeys.length > 0 ? new Set(pool.lessonKeys) : null;
  return deck.entries
    .flatMap((entry) =>
      entry.vocab.filter((item) => {
        const lesson = wordLesson(entry, item);
        return wanted === null || (lesson != null && wanted.has(lesson));
      }),
    )
    .filter((item) => pool.maxLevel == null || (item.level ?? 0) <= pool.maxLevel)
    // One of the chosen tags from each group they are in (see `matchesTags`).
    .filter((item) => matchesTags(item.labels, pool.labels))
    .filter((item) => meaningOf(item, pool.language) && item.surface);
}

/** Which lesson each word is taught in, for the similarity score. */
function lessonLookup(deck: DeckDetail): LessonOf {
  const lessons = new Map<string, string | null>();
  for (const entry of deck.entries) {
    for (const item of entry.vocab) lessons.set(item.id, wordLesson(entry, item));
  }
  return (item) => lessons.get(item.id) ?? null;
}

function promptFor(item: VocabItem, hideReading: boolean): QuizQuestion['prompt'] {
  return {
    vocab_id: item.id,
    kanji: item.kanji,
    surface: item.surface,
    // A reading exercise must not ship the reading it is asking for — mirrors
    // `QuestionPublic.from_question` on the server.
    reading: hideReading ? '' : item.reading,
    segments: hideReading ? [{ text: item.surface, ruby: null }] : item.segments,
  };
}

/**
 * One multiple-choice question per prompt word: the right option and the
 * look-alikes `pickDistractors` finds for it. A word nothing can be told apart
 * from (a deck of near-synonyms) is skipped rather than asked with one option.
 */
function choiceQuestions(
  prompts: VocabItem[],
  pool: VocabItem[],
  choiceCount: number,
  meaning: (item: VocabItem) => string,
  lessonOf: LessonOf,
  build: (item: VocabItem) => Omit<QuizOption, 'id'>,
  promptOf: (item: VocabItem) => QuizQuestion['prompt'],
): GeneratedOffline {
  const keys = new Map<string, AnswerKey>();
  const questions: QuizQuestion[] = [];

  for (const prompt of prompts) {
    const picked = pickDistractors(
      prompt,
      pool,
      Math.max(1, choiceCount - 1),
      meaning,
      Math.random,
      lessonOf,
    );
    if (picked.length === 0) continue;

    const correct: QuizOption = { id: newId(), ...build(prompt) };
    const options = shuffle([correct, ...picked.map((item) => ({ id: newId(), ...build(item) }))]);

    const id = newId();
    keys.set(id, {
      questionId: id,
      vocabId: prompt.id,
      answerType: 'choice',
      correctOptionId: correct.id,
      expectedText: null,
      points: 1,
    });
    questions.push({
      id,
      index: questions.length,
      answer_type: 'choice',
      points: 1,
      prompt: promptOf(prompt),
      options,
    });
  }
  return { questions, keys };
}

export function tangoToImi(
  deck: DeckDetail,
  questionCount: number,
  choiceCount: number,
  poolOptions: PoolOptions = {},
): GeneratedOffline {
  const pool = deckVocab(deck, poolOptions);
  if (pool.length < 2) return { questions: [], keys: new Map() };
  const meaning = (item: VocabItem) => meaningOf(item, poolOptions.language);

  return choiceQuestions(
    sample(pool, questionCount),
    pool,
    choiceCount,
    meaning,
    lessonLookup(deck),
    (item) => ({ text: meaning(item) }),
    (item) => promptFor(item, false),
  );
}

/**
 * The words meaning → word asks for: every usable word. A word written in kana
 * gets kana look-alikes (`similarity.ts`), so the script gives nothing away.
 */
export function meaningToWordPool(deck: DeckDetail, pool: PoolOptions = {}): VocabItem[] {
  return deckVocab(deck, pool);
}

/** The prompt of a meaning → word question: only the meaning, never the word. */
function meaningPrompt(item: VocabItem, meaning: string): QuizQuestion['prompt'] {
  return { vocab_id: item.id, kanji: '', surface: '', reading: '', segments: [], meaning };
}

/**
 * Meaning → word: the meaning is shown, the word is picked from look-alikes.
 * Mirrors `imi_to_tango.py`. The options carry their furigana for after the
 * answer; the prompt carries nothing of the word, which is the answer.
 */
export function imiToTango(
  deck: DeckDetail,
  questionCount: number,
  choiceCount: number,
  poolOptions: PoolOptions = {},
): GeneratedOffline {
  const pool = meaningToWordPool(deck, poolOptions);
  if (pool.length < 2) return { questions: [], keys: new Map() };
  const meaning = (item: VocabItem) => meaningOf(item, poolOptions.language);

  return choiceQuestions(
    sample(pool, questionCount),
    pool,
    choiceCount,
    meaning,
    lessonLookup(deck),
    (item) => ({ text: item.surface, segments: item.segments }),
    (item) => meaningPrompt(item, meaning(item)),
  );
}

/** The words meaning → word, written, asks for: those a learner can type. */
export function writtenWordPool(deck: DeckDetail, pool: PoolOptions = {}): VocabItem[] {
  return deckVocab(deck, pool).filter((item) => isTypableWord(item.reading));
}

/** The words an exercise asks for, whichever it is. */
export function exercisePool(deck: DeckDetail, mode: string, pool: PoolOptions = {}): VocabItem[] {
  if (mode === 'tango_to_reading') return readingPool(deck, pool);
  if (mode === 'imi_to_reading') return writtenWordPool(deck, pool);
  return deckVocab(deck, pool);
}

/** Whether that many words make an exercise: a choice needs something to choose from. */
export function canPractise(mode: string, words: number): boolean {
  return words >= (mode === 'tango_to_reading' || mode === 'imi_to_reading' ? 1 : 2);
}

/** How a word is written: its kanji spelling, or its kana for a word without. */
function writtenForms(item: VocabItem): string[] {
  return optionalForms(containsKanji(item.surface) ? item.surface : item.reading);
}

/**
 * The answer shown as the model: the reading, or with `requireKanji` the word
 * as it is written. `(お)みず` gives the full form. Mirrors `written_model`.
 */
export function writtenModel(prompt: VocabItem, requireKanji = false): string {
  return (requireKanji ? writtenForms(prompt) : optionalForms(prompt.reading))[0];
}

/**
 * Every answer that is right besides the model (`writtenModel`): the reading
 * without an optional part (`みず` for `(お)みず`), its kanji spelling, then
 * each word of the pool meaning (nearly) the same, by reading and by spelling
 * — each both ways when it has an optional part. With `requireKanji`, only
 * kanji spellings: the word's, and each synonym's that has kanji (a synonym
 * written in kana, がくせい beside 学生, would let the reading in); a word itself
 * written without kanji is asked in kana either way. Mirrors `accepted_forms`
 * in `imi_to_reading.py`, in the same order.
 */
export function acceptedForms(
  prompt: VocabItem,
  pool: VocabItem[],
  meaning: (item: VocabItem) => string,
  requireKanji = false,
): string[] {
  const kanji = requireKanji && containsKanji(prompt.surface);
  const formsOf = (item: VocabItem): string[] =>
    kanji
      ? containsKanji(item.surface)
        ? optionalForms(item.surface)
        : []
      : [...optionalForms(item.reading), ...(containsKanji(item.surface) ? optionalForms(item.surface) : [])];
  const model = writtenModel(prompt, kanji);
  const forms: string[] = formsOf(prompt);
  const asked = meaning(prompt);
  for (const item of pool) {
    if (item.id === prompt.id || !meaningsTooClose(meaning(item), asked)) continue;
    forms.push(...formsOf(item));
  }
  return [...new Set(forms)].filter((form) => form !== model);
}

/**
 * Meaning → word, written: the meaning is shown, the word is typed in kana —
 * or, with `requireKanji`, a word that has kanji is typed with them.
 * Mirrors `imi_to_reading.py`. The way to practise writing a word with no
 * kanji, which word → reading cannot ask (the answer would be on screen).
 */
export function imiToReading(
  deck: DeckDetail,
  questionCount: number,
  poolOptions: PoolOptions = {},
  requireKanji = false,
): GeneratedOffline {
  const pool = writtenWordPool(deck, poolOptions);
  const keys = new Map<string, AnswerKey>();
  if (pool.length === 0) return { questions: [], keys };
  const meaning = (item: VocabItem) => meaningOf(item, poolOptions.language);

  const questions = sample(pool, questionCount).map((prompt, index) => {
    const id = newId();
    keys.set(id, {
      questionId: id,
      vocabId: prompt.id,
      answerType: 'text',
      correctOptionId: null,
      // (お)みず: the full form; みず is among the accepted ones.
      expectedText: writtenModel(prompt, requireKanji),
      acceptedForms: acceptedForms(prompt, pool, meaning, requireKanji),
      kanjiOnly: requireKanji && containsKanji(prompt.surface),
      word: { surface: prompt.surface, reading: prompt.reading, segments: prompt.segments },
      points: 1,
    });
    return {
      id,
      index,
      answer_type: 'text' as const,
      points: 1,
      prompt: meaningPrompt(prompt, meaning(prompt)),
      options: [],
    };
  });
  return { questions, keys };
}

/**
 * The words word → reading asks for: only those that have kanji to decode and
 * whose reading is pure kana — some entries mix in katakana loanwords or
 * punctuation, which would be unfair. A reading with an optional part, (お)みず,
 * is right with it and without.
 */
function readingPool(deck: DeckDetail, options: PoolOptions): VocabItem[] {
  return deckVocab(deck, options).filter(
    (item) => containsKanji(item.surface) && isTypableReading(item.reading),
  );
}

export function tangoToReading(
  deck: DeckDetail,
  questionCount: number,
  options: PoolOptions = {},
): GeneratedOffline {
  const pool = readingPool(deck, options);
  const keys = new Map<string, AnswerKey>();
  if (pool.length === 0) return { questions: [], keys };
  // Every entry of the deck, not only the pool: a word written the same as
  // another (十分: じゅっぷん, じゅうぶん) is right read either way, whichever
  // lesson teaches the other reading. Mirrors `tango_to_reading.py`.
  const everyWord = deck.entries.flatMap((entry) => entry.vocab);
  const meaning = (item: VocabItem) => meaningOf(item, options.language);

  const questions = sample(pool, questionCount).map((prompt, index) => {
    const id = newId();
    const readings = wordReadings(prompt, everyWord, meaning);
    const { model, accepted } = wordReadingAnswers(readings);
    keys.set(id, {
      questionId: id,
      vocabId: prompt.id,
      answerType: 'text',
      correctOptionId: null,
      expectedText: model,
      acceptedForms: accepted,
      readings: readings.length > 1 ? readings : undefined,
      points: 1,
    });

    return {
      id,
      index,
      answer_type: 'text' as const,
      points: 1,
      prompt: promptFor(prompt, true),
      options: [],
    };
  });

  return { questions, keys };
}

export const OFFLINE_MODES = [
  'tango_to_imi',
  'tango_to_reading',
  'imi_to_tango',
  'imi_to_reading',
] as const;
export type OfflineMode = (typeof OFFLINE_MODES)[number];

export function isOfflineMode(mode: string): mode is OfflineMode {
  return (OFFLINE_MODES as readonly string[]).includes(mode);
}
