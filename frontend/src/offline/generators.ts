import { wordLesson } from '../lib/lessons';
import { matchesTags } from '../lib/tags';
import { meaningOf } from '../lib/meaning';
import type { DeckDetail, QuizOption, QuizQuestion, RubySegment, VocabItem } from '../types';
import type { WordReading } from './readings';
import { pickDistractors, type LessonOf } from './similarity';

/**
 * What the exercises (`src/exercises/`) make their questions with.
 *
 * Mirrors `backend/app/exercises/base.py`. Keep the two in step — in
 * particular how distractors are chosen (`similarity.ts`), which is also what
 * stops one from accidentally being a second right answer.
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
export function sample<T>(items: T[], k: number): T[] {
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

export function promptFor(item: VocabItem, hideReading: boolean): QuizQuestion['prompt'] {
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

/** The prompt of a meaning → word question: only the meaning, never the word. */
export function meaningPrompt(item: VocabItem, meaning: string): QuizQuestion['prompt'] {
  return { vocab_id: item.id, kanji: '', surface: '', reading: '', segments: [], meaning };
}

type ChoiceInput = {
  deck: DeckDetail;
  /** The words asked... */
  prompts: VocabItem[];
  /** ...and those the wrong options are taken from. */
  words: VocabItem[];
  choiceCount: number;
  meaning: (item: VocabItem) => string;
  optionOf: (item: VocabItem) => Omit<QuizOption, 'id'>;
  promptOf: (item: VocabItem) => QuizQuestion['prompt'];
};

/**
 * One multiple-choice question per prompt word: the right option and the
 * look-alikes `pickDistractors` finds for it. A word nothing can be told apart
 * from (a deck of near-synonyms) is skipped rather than asked with one option.
 */
export function choiceQuestions({
  deck,
  prompts,
  words,
  choiceCount,
  meaning,
  optionOf,
  promptOf,
}: ChoiceInput): GeneratedOffline {
  const lessonOf = lessonLookup(deck);
  const keys = new Map<string, AnswerKey>();
  const questions: QuizQuestion[] = [];

  for (const prompt of prompts) {
    const picked = pickDistractors(
      prompt,
      words,
      Math.max(1, choiceCount - 1),
      meaning,
      Math.random,
      lessonOf,
    );
    if (picked.length === 0) continue;

    const correct: QuizOption = { id: newId(), ...optionOf(prompt) };
    const options = shuffle([correct, ...picked.map((item) => ({ id: newId(), ...optionOf(item) }))]);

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

type TypedAnswer = Pick<AnswerKey, 'expectedText' | 'acceptedForms' | 'readings' | 'word' | 'kanjiOnly'>;

/** One typed question per word, with the answers that are right. */
export function typedQuestions(
  prompts: VocabItem[],
  build: (item: VocabItem) => { prompt: QuizQuestion['prompt']; answer: TypedAnswer },
): GeneratedOffline {
  const keys = new Map<string, AnswerKey>();
  const questions = prompts.map((item, index) => {
    const id = newId();
    const { prompt, answer } = build(item);
    keys.set(id, {
      questionId: id,
      vocabId: item.id,
      answerType: 'text',
      correctOptionId: null,
      points: 1,
      ...answer,
    });
    return { id, index, answer_type: 'text' as const, points: 1, prompt, options: [] };
  });
  return { questions, keys };
}
