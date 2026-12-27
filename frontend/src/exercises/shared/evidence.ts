/**
 * How much an answer proves, from the form of the question it answered. A pick
 * among few options may be a lucky guess, so it counts for less. The server
 * runs the same rule (`backend/app/exercises/evidence.py`); both are held to
 * `data/evidence-fixtures.json`.
 */

export type Form = 'typed' | 'drawn' | 'choice' | 'rating';
export const FORMS: readonly Form[] = ['typed', 'drawn', 'choice', 'rating'];

const FULL_CREDIT = 1;
const PARTIAL_CREDIT = 0.5;

/** From this many options a right pick counts fully: today's choice exercises. */
export const FULL_CHOICES = 4;
/** Below this many a right pick proves nothing for the schedule. */
export const WEAK_CHOICES = 3;

export type Evidence = {
  /** The credit kept for the schedule and the payout. */
  counts: number;
  /** False: kept in statistics only, the schedule does not move. */
  schedules: boolean;
  /** Paid flat and capped, like flash cards. */
  selfGraded: boolean;
};

export function weigh(form: Form, credit: number, options = 0): Evidence {
  if (form === 'rating') return { counts: credit, schedules: true, selfGraded: true };
  if (form !== 'choice') return { counts: credit, schedules: true, selfGraded: false };
  if (options < 2) throw new Error(`a choice needs at least two options, not ${options}`);
  if (credit <= 0 || options >= FULL_CHOICES) return { counts: credit, schedules: true, selfGraded: false };
  if (options >= WEAK_CHOICES) return { counts: Math.min(credit, PARTIAL_CREDIT), schedules: true, selfGraded: false };
  return { counts: Math.min(credit, FULL_CREDIT), schedules: false, selfGraded: true };
}
