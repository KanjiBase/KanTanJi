import type { PoolOptions } from '../offline/generators';
import type { DeckDetail } from '../types';
import type { CardExercise, Exercise, ExerciseOptions, GradedExercise } from './base';
import { cardMeaning, cardRecall, drawKanji } from './cards';
import { imiToReading } from './imi_to_reading';
import { imiToTango } from './imi_to_tango';
import { tangoToImi } from './tango_to_imi';
import { tangoToReading } from './tango_to_reading';
import { tangoToReadingChoice } from './tango_to_reading_choice';

/**
 * The exercises there are, in the order they are offered. Everything that
 * depends on the exercise asks here; how each looks is in `components.ts`.
 */
const GRADED = [tangoToImi, tangoToReading, imiToTango, imiToReading, tangoToReadingChoice] as const;
/** Those today's set is made of. Drawing is a set of its own: a mouse is a poor pen. */
export const CARDS: readonly CardExercise[] = [cardMeaning, cardRecall];

/** Those with a question to show; the cards all look the same (`FlashCard`). */
export type GradedKey = (typeof GRADED)[number]['key'];
export const EXERCISES: readonly Exercise[] = [...GRADED, ...CARDS, drawKanji];
/** Those a class can set as a step. */
export const CLASS_EXERCISES = EXERCISES.filter((exercise) => exercise.offline && !exercise.selfGraded);

/** What homework and links from before there was a choice of exercise mean. */
export const DEFAULT_MODE: string = tangoToImi.key;
/** What a new class plan practises until the teacher says otherwise. */
export const DEFAULT_CLASS_EXERCISES: readonly string[] = [tangoToImi.key, tangoToReading.key];

/** `undefined` for a test, and for an exercise newer than this app. */
export function getExercise(mode: string): Exercise | undefined {
  return EXERCISES.find((exercise) => exercise.key === mode);
}

/** The same, of those the app grades. */
export function getGraded(mode: string): GradedExercise | undefined {
  const exercise = getExercise(mode);
  return exercise?.selfGraded ? undefined : exercise;
}

/** The exercises a set is asked in: the one chosen, or the cards, by turns. */
export function exercisesFor(mode: string | null | undefined): readonly Exercise[] {
  const exercise = mode ? getExercise(mode) : undefined;
  return exercise ? [exercise] : CARDS;
}

/** What an exercise asks for, whichever it is. */
export function exercisePool(deck: DeckDetail, mode: string, pool: PoolOptions = {}): readonly { id: string }[] {
  return getExercise(mode)?.pool(deck, pool) ?? [];
}

/** Whether that many words make an exercise. */
export function canPractise(mode: string, words: number): boolean {
  const exercise = getExercise(mode);
  return exercise !== undefined && words >= exercise.minWords;
}

/** Of the switches turned on, those the exercise has. */
export function optionsFor(exercise: Exercise, chosen: ExerciseOptions): ExerciseOptions {
  return Object.fromEntries(
    exercise.options.filter((option) => chosen[option.key]).map((option) => [option.key, true]),
  );
}
