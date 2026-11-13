import { meaningOf } from '../lib/meaning';
import type { DeckDetail, QuizOption, QuizQuestion, RubySegment, VocabItem } from '../types';
import { containsKanji, isTypableReading, isTypableWord } from './kana';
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
  /** Typed answers that are right besides `expectedText` (meaning → word, written). */
  acceptedForms?: string[];
  /** Meaning prompts: the word asked for, to show once it is answered. */
  word?: { surface: string; reading: string; segments: RubySegment[] };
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
  const tags = pool.labels && pool.labels.length > 0 ? new Set(pool.labels) : null;
  return deck.entries
    .flatMap((entry) =>
      entry.vocab.filter((item) => {
        // A word's own lesson (a personal deck's word without kanji), else its kanji's.
        const lesson = item.lesson ?? entry.lesson ?? null;
        return wanted === null || (lesson != null && wanted.has(lesson));
      }),
    )
    .filter((item) => pool.maxLevel == null || (item.level ?? 0) <= pool.maxLevel)
    .filter((item) => tags === null || (item.labels ?? []).some((label) => tags.has(label)))
    .filter((item) => meaningOf(item, pool.language) && item.surface);
}

/** Which lesson each word is taught in, for the similarity score. */
function lessonLookup(deck: DeckDetail): LessonOf {
  const lessons = new Map<string, string | null>();
  for (const entry of deck.entries) {
    for (const item of entry.vocab) lessons.set(item.id, item.lesson ?? entry.lesson ?? null);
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

/**
 * Every answer that is right besides the prompt's reading: its kanji spelling,
 * then each word of the pool meaning (nearly) the same, by reading and by
 * spelling. Mirrors `accepted_forms` in `imi_to_reading.py`, in the same order.
 */
export function acceptedForms(
  prompt: VocabItem,
  pool: VocabItem[],
  meaning: (item: VocabItem) => string,
): string[] {
  const forms: string[] = [];
  if (containsKanji(prompt.surface)) forms.push(prompt.surface);
  const asked = meaning(prompt);
  for (const item of pool) {
    if (item.id === prompt.id || !meaningsTooClose(meaning(item), asked)) continue;
    forms.push(item.reading);
    if (containsKanji(item.surface)) forms.push(item.surface);
  }
  return [...new Set(forms)].filter((form) => form !== prompt.reading);
}

/**
 * Meaning → word, written: the meaning is shown, the word is typed in kana.
 * Mirrors `imi_to_reading.py`. The way to practise writing a word with no
 * kanji, which word → reading cannot ask (the answer would be on screen).
 */
export function imiToReading(
  deck: DeckDetail,
  questionCount: number,
  poolOptions: PoolOptions = {},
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
      expectedText: prompt.reading,
      acceptedForms: acceptedForms(prompt, pool, meaning),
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

export function tangoToReading(
  deck: DeckDetail,
  questionCount: number,
  options: PoolOptions = {},
): GeneratedOffline {
  // Only words that have kanji to decode and whose reading is pure kana — some
  // entries mix in katakana loanwords or punctuation, which would be unfair.
  const pool = deckVocab(deck, options).filter(
    (item) => containsKanji(item.surface) && isTypableReading(item.reading),
  );
  const keys = new Map<string, AnswerKey>();
  if (pool.length === 0) return { questions: [], keys };

  const questions = sample(pool, questionCount).map((prompt, index) => {
    const id = newId();
    keys.set(id, {
      questionId: id,
      vocabId: prompt.id,
      answerType: 'text',
      correctOptionId: null,
      expectedText: prompt.reading,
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
