import type { AnswerInput } from '../api/quiz';
import type { TranslationKey } from '../i18n';
import type { AnswerKey, GeneratedOffline, PoolOptions } from '../offline/generators';
import type { AnswerResult, AnswerType, DeckDetail, VocabItem } from '../types';

/**
 * What an exercise is, on the device: which words it asks, the questions it
 * makes of them and how an answer is graded. Twin of `backend/app/exercises/`,
 * which grades the same answers again when the session syncs; both are held to
 * `data/exercise-fixtures.json`.
 *
 * A new one is a folder here with its logic (`index.ts`) and its look
 * (`Question.tsx`), and a line in `registry.ts` and in `components.ts`. The
 * check scripts load the logic in Node, which cannot read JSX, so `index.ts`
 * must never import a component.
 */

/** What an exercise trains. Exercises of one skill share an item's progress. */
export type Skill = 'meaning' | 'reading' | 'recall' | 'writing';

/** A switch the learner may turn on. Off is what an exercise does by default. */
export type ExerciseOption = {
  /** The key the server knows it by. */
  key: string;
  offKey: TranslationKey;
  offHintKey: TranslationKey;
  onKey: TranslationKey;
  onHintKey: TranslationKey;
};

/** The switches that are on, by key. */
export type ExerciseOptions = Record<string, boolean>;

export type BuildInput = {
  deck: DeckDetail;
  pool: PoolOptions;
  questionCount: number;
  choiceCount: number;
  options: ExerciseOptions;
};

export type Graded = {
  credit: number;
  /** The form a typed answer was compared with; `null` for a choice. */
  expectedText: string | null;
  diff: AnswerResult['diff'];
  readings: AnswerResult['readings'];
};

/** One answer exactly as given — what the server re-grades. */
export type RawAnswer = {
  vocab_id: string;
  /** What was asked (`items.ts`). */
  item: string;
  /** Its deck and exercise, in a session of several. */
  deck_id?: string;
  mode?: string;
  /** Word → meaning: the meaning picked, as shown. */
  chosen_meaning?: string;
  /** Meaning → word: the word picked, as written. */
  chosen_word?: string;
  /** Typed exercises: what was typed. */
  text?: string;
};

export type Exercise = {
  key: string;
  skill: Skill;
  answerType: AnswerType;
  itemTypes: readonly 'word'[];
  options: readonly ExerciseOption[];
  /** Whether the learner can start it, and a teacher can set it. */
  offline: boolean;
  homework: boolean;
  labelKey: TranslationKey;
  hintKey: TranslationKey;
  /** How homework names it. */
  homeworkLabelKey: TranslationKey;
  /** How many words make an exercise: a choice needs something to choose from. */
  minWords: number;
  /** Whose furigana can be shown and hidden: the word's, the options', nobody's. */
  furigana: 'prompt' | 'options' | null;
  pool(deck: DeckDetail, pool: PoolOptions): VocabItem[];
  build(input: BuildInput): GeneratedOffline;
  grade(input: AnswerInput, key: AnswerKey): Graded;
  /** What was given, in the field the server reads it from. */
  raw(given: string): Pick<RawAnswer, 'chosen_meaning' | 'chosen_word' | 'text'>;
};
