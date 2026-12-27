import type { Skill } from '../exercises/base';
import type { Schedule } from './schedule';

/**
 * How firmly things are known, in five steps. A step goes by how many days a
 * memory lasts, which practice changes and time off does not: a break shrinks
 * nothing here, and nothing here says what waits (PRINCIPLES.md, 9).
 */

/** The days from which each step above the first begins. */
const STEPS = [2, 7, 21, 90] as const;
export const LEVELS = [0, 1, 2, 3, 4] as const;
export type Level = (typeof LEVELS)[number];
/** The first step above nothing: met, and remembered two days or more. */
export const LEARNED: Level = 1;

export const levelOf = (stability: number): Level => STEPS.filter((days) => stability >= days).length as Level;

/**
 * The step of each of these items the learner has met: in one skill, or else in
 * the one it is known best in.
 */
export function itemLevels(schedule: Schedule, among: ReadonlySet<string>, skill?: Skill): Map<string, Level> {
  const levels = new Map<string, Level>();
  for (const state of schedule.states) {
    if (!among.has(state.item) || (skill && state.skill !== skill)) continue;
    const level = levelOf(state.stability);
    if (level >= (levels.get(state.item) ?? 0)) levels.set(state.item, level);
  }
  return levels;
}

/** How many items are at each step, the first step first. */
export function levelCounts(levels: ReadonlyMap<string, Level>): number[] {
  const counts = LEVELS.map(() => 0);
  for (const level of levels.values()) counts[level] += 1;
  return counts;
}
