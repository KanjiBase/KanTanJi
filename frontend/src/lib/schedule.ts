import type { Skill } from '../exercises/base';
import { ratingOf, review } from '../offline/fsrs';
import type { OutboxOp } from '../offline/store/types';

/**
 * What the learner knows by now, item by item, as `GET /schedule` sends it.
 * Nothing in it is "due": how many items wait is never told to anybody
 * (PRINCIPLES.md, 9).
 */
export type ItemState = {
  item: string;
  skill: Skill;
  /** Days until it is remembered with 90 % probability, and how hard it is, 1 to 10 (`offline/fsrs.ts`). */
  stability: number;
  difficulty: number;
  last_reviewed_at: string;
  reviews: number;
  /** How many times it was forgotten after having been known. */
  lapses: number;
};

export type Schedule = {
  states: ItemState[];
  /** When a flash card was last rated. */
  last_cards_at: string | null;
};

export const EMPTY_SCHEDULE: Schedule = { states: [], last_cards_at: null };

/** One answer as a finished session keeps it for the device (`local_schedule`). */
export type Reviewed = { item: string; skill: Skill; credit: number };

const DAY = 86_400_000;

export const stateKey = (item: string, skill: Skill) => `${skill} ${item}`;

export function daysSince(state: ItemState, now: number): number {
  return Math.max(0, now - Date.parse(state.last_reviewed_at)) / DAY;
}

/**
 * The schedule with the practice in these operations added to it, as the
 * server will work it out once they sync. What it has already is not added twice.
 */
export function withPractice(schedule: Schedule, ops: OutboxOp[]): Schedule {
  const states = new Map(schedule.states.map((state) => [stateKey(state.item, state.skill), state]));
  let lastCards = schedule.last_cards_at;
  for (const op of ops) {
    if (op.kind !== 'practice.finished' || !Array.isArray(op.local_schedule)) continue;
    const at = String(op.completed_at);
    const reviewed = op.local_schedule as Reviewed[];
    const had = new Set(
      reviewed
        .map(({ item, skill }) => stateKey(item, skill))
        .filter((key) => Date.parse(states.get(key)?.last_reviewed_at ?? '') === Date.parse(at)),
    );
    for (const { item, skill, credit } of reviewed) {
      const key = stateKey(item, skill);
      if (had.has(key)) continue;
      const before = states.get(key);
      const rating = ratingOf(credit);
      states.set(key, {
        item,
        skill,
        ...review(before ?? null, rating, before ? daysSince(before, Date.parse(at)) : 0),
        last_reviewed_at: at,
        reviews: (before?.reviews ?? 0) + 1,
        lapses: (before?.lapses ?? 0) + (before && rating === 'again' ? 1 : 0),
      });
    }
    if (op.local_cards && (lastCards === null || Date.parse(at) > Date.parse(lastCards))) lastCards = at;
  }
  return { states: [...states.values()], last_cards_at: lastCards };
}
