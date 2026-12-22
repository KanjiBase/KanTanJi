import type { PoolOptions } from '../offline/generators';
import type { DeckDetail, VocabItem } from '../types';
import type { Exercise, ExerciseOptions } from './base';
import { imiToReading } from './imi_to_reading';
import { imiToTango } from './imi_to_tango';
import { tangoToImi } from './tango_to_imi';
import { tangoToReading } from './tango_to_reading';

/**
 * The exercises there are, in the order they are offered. Everything that
 * depends on the exercise asks here; how each looks is in `components.ts`.
 */
const ALL = [tangoToImi, tangoToReading, imiToTango, imiToReading] as const;

export type ExerciseKey = (typeof ALL)[number]['key'];
export const EXERCISES: readonly Exercise[] = ALL;

/** What homework and links from before there was a choice of exercise mean. */
export const DEFAULT_MODE: string = tangoToImi.key;

/** `undefined` for a test, and for an exercise newer than this app. */
export function getExercise(mode: string): Exercise | undefined {
  return EXERCISES.find((exercise) => exercise.key === mode);
}

/** The words an exercise asks for, whichever it is. */
export function exercisePool(deck: DeckDetail, mode: string, pool: PoolOptions = {}): VocabItem[] {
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
