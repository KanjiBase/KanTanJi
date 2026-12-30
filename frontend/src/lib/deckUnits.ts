import type { DeckDetail, Lesson } from '../types';
import { BEHIND, deckProgress, type DeckProgress } from './deckProgress';
import { lessonNameOf, titleOf } from './languages';
import type { ActiveDecksChoice, OrderChoice, UnitRef } from './preferences';
import type { Schedule } from './schedule';

/**
 * What the learner calls a deck. KanjiBase's order is stored as one deck with
 * lessons, but it is a group: each of its lessons is a deck to learn, and so
 * is any deck of the learner's own or shared with them.
 */
export type Unit = {
  key: string;
  ref: UnitRef;
  deck: DeckDetail;
  /** The part of the order it is; `null` for a deck in one piece. */
  lesson: Lesson | null;
};

/** What the learner decided about learning; `order` is `null` until they were asked. */
export type Learning = { order: OrderChoice | null; active: ActiveDecksChoice | null };

export const unitKey = ({ deck_id, lesson }: UnitRef): string => (lesson === null ? deck_id : `${deck_id}#${lesson}`);

export const unitTitle = ({ deck, lesson }: Unit, language: string): string =>
  lesson ? lessonNameOf(lesson, language) : titleOf(deck, language);

/** A course of KanjiBase is a group of decks, and so is the deck chosen as the order. */
export const isGroup = (deck: DeckDetail, orderId: string | null = null): boolean =>
  (deck.lessons ?? []).length > 0 && (deck.kind === 'library' || deck.id === orderId);

export function unitsOf(deck: DeckDetail, orderId: string | null = null): Unit[] {
  const unit = (lesson: Lesson | null): Unit => {
    const ref = { deck_id: deck.id, lesson: lesson?.key ?? null };
    return { key: unitKey(ref), ref, deck, lesson };
  };
  return isGroup(deck, orderId) ? (deck.lessons ?? []).map(unit) : [unit(null)];
}

/** The kanji of a deck in the order they are taught. */
export function kanjiOf(deck: DeckDetail): string[] {
  const listed = (deck.lessons ?? []).flatMap((lesson) => lesson.kanji);
  return [...new Set([...listed, ...deck.entries.map((entry) => entry.kanji).filter(Boolean)])];
}

export const kanjiIn = ({ deck, lesson }: Unit): string[] => lesson?.kanji ?? kanjiOf(deck);

/** The kanji before the one the learner starts from: known from elsewhere, so never new. */
export function beforeStart(deck: DeckDetail, start: string | null | undefined): Set<string> {
  const all = kanjiOf(deck);
  return new Set(start ? all.slice(0, Math.max(0, all.indexOf(start))) : []);
}

const orderDeck = (decks: DeckDetail[], { order }: Learning): DeckDetail | null =>
  decks.find((deck) => deck.id === order?.deck_id) ?? null;

/** The deck of the order that has the starting kanji, else its first. */
export function startUnit(deck: DeckDetail, start: string | null | undefined): Unit | null {
  const units = unitsOf(deck, deck.id);
  return units.find((unit) => start && kanjiIn(unit).includes(start)) ?? units[0] ?? null;
}

/**
 * The decks being learned: those of the order in its sequence, then the others
 * as they were added. Until the learner has said, the one they start in.
 */
export function activeUnits(decks: DeckDetail[], learning: Learning): Unit[] {
  const order = orderDeck(decks, learning);
  if (learning.active === null) {
    const first = order && startUnit(order, learning.order?.start);
    return first ? [first] : [];
  }
  const inOrder = order ? unitsOf(order, order.id) : [];
  const chosen = new Set(learning.active.decks.map(unitKey));
  const others = learning.active.decks.flatMap((ref) => {
    const deck = decks.find((one) => one.id === ref.deck_id);
    if (!deck || deck === order) return [];
    return unitsOf(deck).filter((unit) => unit.key === unitKey(ref));
  });
  return [...inOrder.filter((unit) => chosen.has(unit.key)), ...others];
}

/** How far along a deck is; in the order, what comes before the start counts as known. */
export function unitProgress(units: Unit[], learning: Learning, schedule: Schedule, language: string | null): Map<string, number> {
  const whole = new Map<string, DeckProgress>();
  return new Map(
    units.map((unit) => {
      const { deck, lesson } = unit;
      const known = deck.id === learning.order?.deck_id ? beforeStart(deck, learning.order?.start) : new Set<string>();
      const progress = whole.get(deck.id) ?? deckProgress(deck, schedule, language, known);
      whole.set(deck.id, progress);
      return [unit.key, lesson ? (progress.lessons.find((one) => one.key === lesson.key)?.known ?? 0) : progress.known];
    }),
  );
}

/** Whether a deck is behind the learner: a few stubborn words do not hold them back. */
export const isLearned = (known: number): boolean => known >= BEHIND;

/**
 * The deck of the order to go on with, once every active one is learned: the
 * first after the start that is neither. `null` while there is something to
 * learn, without an order, and at its end.
 */
export function nextUnit(decks: DeckDetail[], learning: Learning, schedule: Schedule, language: string | null): Unit | null {
  const order = orderDeck(decks, learning);
  if (!order) return null;
  const active = activeUnits(decks, learning);
  const units = unitsOf(order, order.id);
  const known = unitProgress([...units, ...active], learning, schedule, language);
  if (active.some((unit) => !isLearned(known.get(unit.key)!))) return null;
  const from = units.findIndex((unit) => unit.key === startUnit(order, learning.order?.start)?.key);
  const taken = new Set(active.map((unit) => unit.key));
  return units.slice(from).find((unit) => !taken.has(unit.key) && !isLearned(known.get(unit.key)!)) ?? null;
}

/**
 * Where somebody with a history could start: the first kanji of the deck after
 * the last one they know, as what comes before it was learned elsewhere.
 */
export function suggestedStart(deck: DeckDetail, schedule: Schedule, language: string | null): string | null {
  const units = unitsOf(deck, deck.id);
  const known = unitProgress(units, { order: null, active: null }, schedule, language);
  const last = units.map((unit) => isLearned(known.get(unit.key)!)).lastIndexOf(true);
  return kanjiIn(units[Math.min(last + 1, units.length - 1)] ?? { deck, lesson: null })[0] ?? null;
}

/** With one deck learned or not from now on. Says all of them, also those active so far without a say. */
export function withActive(decks: DeckDetail[], learning: Learning, refs: UnitRef[], on: boolean): ActiveDecksChoice {
  const changed = new Set(refs.map(unitKey));
  // One not on this device stays as it is.
  const now = learning.active?.decks ?? activeUnits(decks, learning).map((unit) => unit.ref);
  const rest = now.filter((ref) => !changed.has(unitKey(ref)));
  return { decks: on ? [...rest, ...refs] : rest };
}

/** Where in the order a deck belongs: at the middle one of its kanji. `null` when it shares none. */
export function placeInOrder(deck: DeckDetail, order: DeckDetail | null): number | null {
  if (!order) return null;
  const places = new Map(kanjiOf(order).map((kanji, place) => [kanji, place]));
  const own = kanjiOf(deck).flatMap((kanji) => places.get(kanji) ?? []).sort((a, b) => a - b);
  return own.length ? own[Math.floor(own.length / 2)] : null;
}
