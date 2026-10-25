import { meaningOf } from '../lib/meaning';
import type { DeckDetail, QuizOption, QuizQuestion, VocabItem } from '../types';
import { containsKanji, isTypableReading } from './kana';

/**
 * Port of `backend/app/services/generators/`.
 *
 * Mirrors `tango_to_imi.py` and `tango_to_reading.py`. Keep the two in step —
 * in particular the distinct-meaning rule below, which is the thing that stops
 * a distractor from accidentally being a second correct answer.
 */

/** The answer the client must not show until the question has been answered. */
export type AnswerKey = {
  questionId: string;
  /** The word asked about. What the server re-grades the answer against. */
  vocabId: string;
  answerType: 'choice' | 'text';
  correctOptionId: string | null;
  expectedText: string | null;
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
    .filter((entry) => wanted === null || (entry.lesson != null && wanted.has(entry.lesson)))
    .flatMap((entry) => entry.vocab)
    .filter((item) => pool.maxLevel == null || (item.level ?? 0) <= pool.maxLevel)
    .filter((item) => meaningOf(item, pool.language) && item.surface);
}

/** Key used to detect meanings that would make an option indistinguishable. */
function normaliseMeaning(meaning: string): string {
  return meaning.toLowerCase().split(/\s+/).filter(Boolean).join(' ');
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

export function tangoToImi(
  deck: DeckDetail,
  questionCount: number,
  choiceCount: number,
  poolOptions: PoolOptions = {},
): GeneratedOffline {
  const pool = deckVocab(deck, poolOptions);
  const meaning = (item: VocabItem) => meaningOf(item, poolOptions.language);
  const keys = new Map<string, AnswerKey>();
  if (pool.length < 2) return { questions: [], keys };

  // One representative per distinct meaning, so distractors can never be a
  // second correct answer.
  const byMeaning = new Map<string, VocabItem>();
  for (const item of pool) {
    const key = normaliseMeaning(meaning(item));
    if (!byMeaning.has(key)) byMeaning.set(key, item);
  }

  const options = Math.max(2, Math.min(choiceCount, byMeaning.size));
  const prompts = sample(pool, questionCount);

  const questions = prompts.map((prompt, index) => {
    const correctKey = normaliseMeaning(meaning(prompt));
    const distractors = sample(
      [...byMeaning.keys()].filter((key) => key !== correctKey),
      options - 1,
    );

    const correct: QuizOption = { id: newId(), text: meaning(prompt) };
    const all = shuffle([
      correct,
      ...distractors.map((key) => ({ id: newId(), text: meaning(byMeaning.get(key)!) })),
    ]);

    const id = newId();
    keys.set(id, {
      questionId: id,
      vocabId: prompt.id,
      answerType: 'choice',
      correctOptionId: correct.id,
      expectedText: null,
      points: 1,
    });

    return {
      id,
      index,
      answer_type: 'choice' as const,
      points: 1,
      prompt: promptFor(prompt, false),
      options: all,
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

export const OFFLINE_MODES = ['tango_to_imi', 'tango_to_reading'] as const;
export type OfflineMode = (typeof OFFLINE_MODES)[number];

export function isOfflineMode(mode: string): mode is OfflineMode {
  return (OFFLINE_MODES as readonly string[]).includes(mode);
}
