/**
 * How well a learner knows one thing, and how that changes with each answer.
 *
 * FSRS-6 with its default parameters: a port of the server's
 * `app/services/fsrs.py`, which says more. Both are held to
 * `data/schedule-fixtures.json` (`npm run check:schedule`).
 */

/** `stability`: days until it is remembered with 90 % probability. `difficulty`: 1 to 10. */
export type Memory = { stability: number; difficulty: number };

export type Rating = 'again' | 'hard' | 'good';

const W = [
  0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
  1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542,
];
export const RETENTION = 0.9;
const MAX_INTERVAL = 36500;
const DECAY = -W[20];
const FACTOR = 0.9 ** (1 / DECAY) - 1;
const MIN_STABILITY = 0.001;

const GRADE: Record<Rating, number> = { again: 1, hard: 2, good: 3 };
const EASY = 4;

/** What each rating is worth, as the server counts it. */
export const CREDIT: Record<Rating, number> = { again: 0, hard: 0.5, good: 1 };

/** Right, one character off (or *Almost*), wrong. */
export function ratingOf(credit: number): Rating {
  return credit >= 1 ? 'good' : credit > 0 ? 'hard' : 'again';
}

/** How likely it is to be remembered after `days`. */
export function retrievability(memory: Memory, days: number): number {
  return (1 + (FACTOR * Math.max(0, Math.floor(days))) / memory.stability) ** DECAY;
}

/** Whole days until it is remembered with a probability of `RETENTION`. */
export function interval(memory: Memory): number {
  const days = (memory.stability / FACTOR) * (RETENTION ** (1 / DECAY) - 1);
  return Math.min(Math.max(Math.round(days), 1), MAX_INTERVAL);
}

/** `memory` after an answer `days` after the last one; `null`: the first. */
export function review(memory: Memory | null, rating: Rating, days: number): Memory {
  const grade = GRADE[rating];
  if (memory === null) {
    return { stability: Math.max(W[grade - 1], MIN_STABILITY), difficulty: clamp(firstDifficulty(grade)) };
  }
  const stability =
    days < 1
      ? sameDay(memory.stability, grade)
      : rating === 'again'
        ? forgotten(memory, retrievability(memory, days))
        : remembered(memory, retrievability(memory, days), grade);
  return { stability: Math.max(stability, MIN_STABILITY), difficulty: nextDifficulty(memory.difficulty, grade) };
}

const firstDifficulty = (grade: number) => W[4] - Math.exp(W[5] * (grade - 1)) + 1;

function nextDifficulty(difficulty: number, grade: number): number {
  const damped = difficulty + ((10 - difficulty) * -(W[6] * (grade - 3))) / 9;
  return clamp(W[7] * firstDifficulty(EASY) + (1 - W[7]) * damped);
}

function sameDay(stability: number, grade: number): number {
  const growth = Math.exp(W[17] * (grade - 3 + W[18])) * stability ** -W[19];
  return stability * (grade < GRADE.hard ? growth : Math.max(growth, 1));
}

function remembered(memory: Memory, recall: number, grade: number): number {
  return (
    memory.stability *
    (1 +
      Math.exp(W[8]) *
        (11 - memory.difficulty) *
        memory.stability ** -W[9] *
        (Math.exp((1 - recall) * W[10]) - 1) *
        (grade === GRADE.hard ? W[15] : 1))
  );
}

function forgotten(memory: Memory, recall: number): number {
  const longTerm =
    W[11] *
    memory.difficulty ** -W[12] *
    ((memory.stability + 1) ** W[13] - 1) *
    Math.exp((1 - recall) * W[14]);
  return Math.min(longTerm, memory.stability / Math.exp(W[17] * W[18]));
}

const clamp = (difficulty: number) => Math.min(Math.max(difficulty, 1), 10);
