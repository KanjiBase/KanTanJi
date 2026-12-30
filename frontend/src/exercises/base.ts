import type { AnswerInput } from '../api/quiz';
import type { TranslationKey } from '../i18n';
import type { AnswerKey, GeneratedOffline, PoolOptions } from '../offline/generators';
import type { AnswerResult, AnswerType, DeckDetail, VocabItem } from '../types';
import type { Item } from './items';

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

type Declared = {
  key: string;
  skill: Skill;
  answerType: AnswerType | 'card';
  itemTypes: readonly Item['type'][];
  options: readonly ExerciseOption[];
  /** Whether the learner can start it, and a teacher can set it. */
  offline: boolean;
  homework: boolean;
  /** Whether it can be asked by turns with others: one question on one screen, unlike a game. */
  mixable: boolean;
  labelKey: TranslationKey;
  hintKey: TranslationKey;
  /** How homework names it. */
  homeworkLabelKey: TranslationKey;
  /** How many words make an exercise: a choice needs something to choose from. */
  minWords: number;
};

/** An exercise the app grades: a question, an answer, points. */
export type GradedExercise = Declared & {
  selfGraded: false;
  /** The words it asks, as the server will check them. */
  pool(deck: DeckDetail, pool: PoolOptions): VocabItem[];
  /** Whose furigana can be shown and hidden: the word's, the options', nobody's. */
  furigana: 'prompt' | 'options' | null;
  build(input: BuildInput): GeneratedOffline;
  grade(input: AnswerInput, key: AnswerKey): Graded;
  /** What was given, in the field the server reads it from. */
  raw(given: string): Pick<RawAnswer, 'chosen_meaning' | 'chosen_word' | 'text'>;
};

/**
 * A flash card: turned over, then rated by the learner. The rating moves the
 * schedule and nothing that says how good somebody is.
 */
export type CardExercise = Declared & {
  selfGraded: true;
  pool(deck: DeckDetail, pool: PoolOptions): Item[];
  /** What is shown first: the word or kanji itself, or its meaning. */
  front: 'item' | 'meaning';
  /** Whether the answer is drawn before it is shown. */
  drawn: boolean;
};

export type Exercise = GradedExercise | CardExercise;
