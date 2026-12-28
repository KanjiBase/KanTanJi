import { RETENTION, retrievability } from '../offline/fsrs';
import { localDay } from '../offline/garden';
import { daysSince, type ItemState } from './schedule';

/**
 * Which items a game session is dealt, out of those it may use.
 *
 * Most of the hand is what is fading, some is known (to keep it), a little is
 * new, and what was answered today comes only when nothing else is left. Each
 * item carries a label of how it stands, never a count of what waits
 * (PRINCIPLES.md, 9). The server deals the same way for outside games
 * (`backend/app/services/practice_queue.py`); both are held to
 * `data/queue-fixtures.json`.
 */

export type Mix = 'mixed' | 'review' | 'new';
export type Standing = 'new' | 'learning' | 'known' | 'faded' | 'often_missed';

/** Share of the hand new items may take. */
export const NEW_SHARE: Record<Mix, number> = { mixed: 0.1, review: 0, new: 0.5 };
/** Days a memory must hold before the item counts as known, not learning. */
const KNOWN_AFTER = 7;
/** From this difficulty, 1 to 10, an item forgotten before keeps being missed. */
const TRICKY = 7;

export type Candidate = {
  item: string;
  /** Where it comes among new items; absent: it may not be new in this session. */
  newOrder?: number;
};

export type Dealt = { item: string; standing: Standing };

type Known = { item: string; recall: number; standing: Standing };

function standingOf(states: ItemState[], recall: number): Standing {
  if (states.some((state) => state.lapses > 0 && state.difficulty >= TRICKY)) return 'often_missed';
  if (recall < RETENTION) return 'faded';
  if (Math.min(...states.map((state) => state.stability)) < KNOWN_AFTER) return 'learning';
  return 'known';
}

class Hand {
  readonly dealt: Dealt[] = [];
  private readonly items = new Set<string>();

  add(cards: Iterable<Dealt>, upTo: number): void {
    for (const card of cards) {
      if (this.dealt.length >= upTo) return;
      if (this.items.has(card.item)) continue;
      this.items.add(card.item);
      this.dealt.push(card);
    }
  }
}

export type DealOptions = {
  skills: readonly string[];
  size: number;
  now: number;
  utcOffsetMinutes?: number;
  mix?: Mix;
};

/**
 * Up to `size` of the candidates. An item is judged by its states in the
 * skills asked about, or, never asked in those, by any it has.
 */
export function deal(
  candidates: readonly Candidate[],
  states: readonly ItemState[],
  { skills, size, now, utcOffsetMinutes = -new Date(now).getTimezoneOffset(), mix = 'mixed' }: DealOptions,
): Dealt[] {
  const byItem = new Map<string, ItemState[]>();
  for (const state of states) byItem.set(state.item, [...(byItem.get(state.item) ?? []), state]);
  const today = localDay(now, utcOffsetMinutes);

  const known: Known[] = [];
  const fresh: { order: number; place: number; item: string }[] = [];
  const answeredToday: Known[] = [];
  const seen = new Set<string>();
  candidates.forEach((candidate, place) => {
    if (seen.has(candidate.item)) return;
    seen.add(candidate.item);
    const own = byItem.get(candidate.item) ?? [];
    if (!own.length) {
      if (candidate.newOrder !== undefined) fresh.push({ order: candidate.newOrder, place, item: candidate.item });
      return;
    }
    const asked = own.filter((state) => skills.includes(state.skill));
    const relevant = asked.length ? asked : own;
    const recall = Math.min(...relevant.map((state) => retrievability(state, daysSince(state, now))));
    const entry = { item: candidate.item, recall, standing: standingOf(relevant, recall) };
    if (own.some((state) => localDay(Date.parse(state.last_reviewed_at), utcOffsetMinutes) === today)) {
      answeredToday.push(entry);
    } else {
      known.push(entry);
    }
  });

  // Best remembered first: what is closest to being kept is the most worth saving.
  known.sort((a, b) => b.recall - a.recall);
  const dealt = ({ item, standing }: Known): Dealt => ({ item, standing });
  const faded = known.filter((one) => one.recall < RETENTION).map(dealt);
  const holding = known.filter((one) => one.recall >= RETENTION).reverse().map(dealt);
  fresh.sort((a, b) => a.order - b.order || a.place - b.place);
  const fresher = fresh.map(({ item }): Dealt => ({ item, standing: 'new' }));
  answeredToday.sort((a, b) => a.recall - b.recall);
  const again = answeredToday.map(dealt);

  const newPlaces = Math.floor(size * NEW_SHARE[mix]);
  const rest = size - newPlaces;
  const fadedPlaces = Math.floor((2 * rest + 1) / 3);

  const hand = new Hand();
  if (mix === 'new') hand.add(fresher, newPlaces);
  const start = hand.dealt.length;
  // One place is for the most faded, or it would wait for ever behind the rest.
  hand.add(faded, start + fadedPlaces - 1);
  hand.add([...faded].reverse(), start + fadedPlaces);
  hand.add(holding, hand.dealt.length + rest - fadedPlaces);
  if (mix !== 'new') hand.add(fresher, hand.dealt.length + newPlaces);
  for (const more of [holding, faded, fresher, again]) hand.add(more, size);
  return hand.dealt;
}
