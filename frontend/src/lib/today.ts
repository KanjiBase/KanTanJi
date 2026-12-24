import type { CardExercise } from '../exercises/base';
import { drawKanji } from '../exercises/cards';
import { refOf, type Item } from '../exercises/items';
import { CARDS } from '../exercises/registry';
import type { FlashCard } from '../offline/cards';
import { RETENTION, retrievability } from '../offline/fsrs';
import { sample, type PoolOptions } from '../offline/generators';
import { localDay } from '../offline/garden';
import type { Classroom, DeckDetail } from '../types';
import { classDecks, startingDeck } from './focus';
import { wordLesson } from './lessons';
import type { PracticeChoice } from './preferences';
import { daysSince, stateKey, type ItemState, type Schedule } from './schedule';

/**
 * Which flash cards to look at now.
 *
 * What is waiting is never a debt (PRINCIPLES.md, 9): a set is as big after two
 * months away as after a day, starts with what is best remembered, and nobody
 * is told how many cards were left out of it. So nothing here returns a count.
 */

export const SET_SIZES = [5, 10, 20] as const;
export type SetSize = (typeof SET_SIZES)[number];
export const DEFAULT_SIZE: SetSize = 10;

/** As few cards as make a day count, which a set always tries to have. */
export const SMALLEST: SetSize = 5;
/** New cards take at most this share of a set, and only places nothing waits for. */
const NEW_SHARE = 0.3;
/** Days a meaning must hold before the word itself is asked for (PRINCIPLES.md, 6). */
const RECALL_AFTER = 7;
/** Days the writing of a kanji must hold before it is drawn from memory. */
const FROM_MEMORY_AFTER = 7;
/** From this difficulty, 1 to 10, or once forgotten, a card is a tricky one. */
const TRICKY = 7;

/** A deck to take cards from. */
export type Source = {
  deck: DeckDetail;
  /** The part of it in play. */
  pool?: Omit<PoolOptions, 'language'>;
  /** Whether new cards may come out of it, and which lessons they come from first. */
  introduces: boolean;
  startWith?: string[];
};

export type Deal = {
  sources: Source[];
  schedule: Schedule;
  language: string | null;
  size: number;
  now: number;
  utcOffsetMinutes?: number;
};

type Known = { card: FlashCard; state: ItemState; recall: number };
type Hand = { waiting: Known[]; ahead: Known[]; fresh: FlashCard[]; known: Known[] };

/** Everything that could be shown, sorted into what is what. */
function sortOut({ sources, schedule, language, now, utcOffsetMinutes }: Deal): Hand {
  const offset = utcOffsetMinutes ?? -new Date(now).getTimezoneOffset();
  const states = new Map(schedule.states.map((state) => [stateKey(state.item, state.skill), state]));
  const seenToday = new Set(
    schedule.states
      .filter((state) => localDay(Date.parse(state.last_reviewed_at), offset) === localDay(now, offset))
      .map((state) => state.item),
  );

  const known: Known[] = [];
  const fresh: { card: FlashCard; place: number[] }[] = [];
  const further: FlashCard[] = [];
  const taken = new Set<string>();
  for (const { deck, pool, introduces, startWith } of sources) {
    const lessons = new Map((deck.lessons ?? []).map((lesson, place) => [lesson.key, place]));
    const teachesAt = new Map(deck.entries.flatMap((entry, place) => entry.vocab.map((word) => [word.id, { entry, place }] as const)));
    const entryAt = new Map(deck.entries.map((entry, place) => [entry, place]));
    for (const item of CARDS[0].pool(deck, { ...pool, language })) {
      const ref = refOf(item);
      if (taken.has(ref)) continue;
      taken.add(ref);
      if (seenToday.has(ref)) continue;

      const cardOf = (exercise: CardExercise): FlashCard => ({ deckId: deck.id, exercise, item });
      let meaning: ItemState | undefined;
      let isNew = introduces;
      for (const exercise of CARDS) {
        const state = states.get(stateKey(ref, exercise.skill));
        if (exercise.skill === 'meaning') meaning = state;
        if (state) {
          isNew = false;
          known.push({ card: cardOf(exercise), state, recall: retrievability(state, daysSince(state, now)) });
        } else if (exercise.skill !== 'meaning' && meaning && meaning.stability >= RECALL_AFTER) {
          further.push(cardOf(exercise));
        }
      }
      if (!isNew) continue;

      const { entry, place } = item.type === 'word' ? teachesAt.get(item.id)! : { entry: item.entry, place: entryAt.get(item.entry)! };
      const lesson = item.type === 'word' ? wordLesson(entry, item.word) : (entry.lesson ?? null);
      const level = item.type === 'word' ? (item.word.level ?? 0) : 0;
      // Its kanji are not taught yet.
      if (level > 1) continue;
      fresh.push({
        card: cardOf(CARDS[0]),
        place: [
          startWith?.length && !(lesson && startWith.includes(lesson)) ? 1 : 0,
          (lesson != null ? lessons.get(lesson) : undefined) ?? lessons.size,
          level,
          place,
          item.type === 'kanji' ? 0 : 1,
        ],
      });
    }
  }
  fresh.sort((a, b) => a.place.reduce((order, value, index) => order || value - b.place[index], 0));

  known.sort((a, b) => b.recall - a.recall);
  return {
    known,
    waiting: known.filter((one) => one.recall < RETENTION),
    ahead: known.filter((one) => one.recall >= RETENTION).reverse(),
    fresh: alternate(fresh.map(({ card }) => card), further),
  };
}

/** New items and new questions about known ones, by turns, so neither holds up the other. */
function alternate<T>(a: T[], b: T[]): T[] {
  return Array.from({ length: Math.max(a.length, b.length) }, (_, place) => [a[place], b[place]])
    .flat()
    .filter((one) => one !== undefined);
}

/** Cards into a set, one per word or kanji, until it is full. */
class Hands {
  readonly cards: FlashCard[] = [];
  private readonly items = new Set<string>();

  add(cards: FlashCard[], upTo: number): void {
    for (const card of cards) {
      if (this.cards.length >= upTo) return;
      const ref = refOf(card.item);
      if (this.items.has(ref)) continue;
      this.items.add(ref);
      this.cards.push(card);
    }
  }
}

/** Today's set. Empty when there is nothing to show at all. */
export function todaySet(deal: Deal): FlashCard[] {
  const { waiting, ahead, fresh } = sortOut(deal);
  const { size } = deal;
  const hand = new Hands();
  const cards = waiting.map((one) => one.card);
  // One place is for the most faded card, or it would wait for ever behind the rest.
  hand.add(cards, size - 1);
  hand.add(cards.reverse(), size);
  hand.add(fresh, Math.min(size, hand.cards.length + Math.floor(size * NEW_SHARE)));
  const enough = Math.min(size, SMALLEST);
  hand.add(ahead.map((one) => one.card), enough);
  hand.add(fresh, enough);
  return hand.cards;
}

/** A few cards never seen before. */
export function newSet(deal: Deal): FlashCard[] {
  const hand = new Hands();
  hand.add(sortOut(deal).fresh.filter((card) => card.exercise.skill === 'meaning'), SMALLEST);
  return hand.cards;
}

/** A few that keep slipping, the hardest first. */
export function trickySet(deal: Deal): FlashCard[] {
  const hand = new Hands();
  const tricky = sortOut(deal).known.filter(({ state }) => state.lapses > 0 || state.difficulty >= TRICKY);
  tricky.sort((a, b) => b.state.difficulty - a.state.difficulty);
  hand.add(tricky.map((one) => one.card), SMALLEST);
  return hand.cards;
}

/**
 * Kanji to draw: those that wait, best remembered first, then others in the
 * order they are taught, then those drawn lately. None twice in a day.
 */
export function drawSet({ sources, schedule, language, size, now, utcOffsetMinutes }: Deal): FlashCard[] {
  const offset = utcOffsetMinutes ?? -new Date(now).getTimezoneOffset();
  const written = new Map(schedule.states.filter((state) => state.skill === drawKanji.skill).map((state) => [state.item, state]));
  const studied = new Set(schedule.states.map((state) => state.item));
  const known: Known[] = [];
  const fresh: FlashCard[] = [];
  for (const { deck, pool, introduces } of sources) {
    for (const item of drawKanji.pool(deck, { ...pool, language })) {
      const card = { deckId: deck.id, exercise: drawKanji, item };
      const state = written.get(refOf(item));
      if (!state) {
        if (introduces || studied.has(refOf(item))) fresh.push(card);
      } else if (localDay(Date.parse(state.last_reviewed_at), offset) !== localDay(now, offset)) {
        known.push({ card, state, recall: retrievability(state, daysSince(state, now)) });
      }
    }
  }
  known.sort((a, b) => b.recall - a.recall);
  const hand = new Hands();
  hand.add(known.filter((one) => one.recall < RETENTION).map((one) => one.card), size);
  hand.add(fresh, size);
  hand.add(known.filter((one) => one.recall >= RETENTION).reverse().map((one) => one.card), size);
  return hand.cards;
}

/** The cards that are drawn, each with its outline until writing it holds. */
export function withOutlines(cards: FlashCard[], { states }: Schedule): FlashCard[] {
  const firm = new Set(
    states.filter((state) => state.skill === drawKanji.skill && state.stability >= FROM_MEMORY_AFTER).map((state) => state.item),
  );
  return cards.map((card) => (card.exercise.drawn ? { ...card, outline: !firm.has(refOf(card.item)) } : card));
}

/** Any cards of one exercise out of one deck, as Custom practice asks for them. */
export function chosenSet(exercise: CardExercise, { deck, pool }: Pick<Source, 'deck' | 'pool'>, language: string | null, size: number): FlashCard[] {
  const items: Item[] = exercise.pool(deck, { ...pool, language });
  const hand = new Hands();
  hand.add(sample(items, items.length).map((item) => ({ deckId: deck.id, exercise, item })), size);
  return hand.cards;
}

/** Whether a set of cards was looked at today. */
export function doneToday(schedule: Schedule, now: number, utcOffsetMinutes = -new Date(now).getTimezoneOffset()): boolean {
  return (
    schedule.last_cards_at !== null &&
    localDay(Date.parse(schedule.last_cards_at), utcOffsetMinutes) === localDay(now, utcOffsetMinutes)
  );
}

/**
 * Where cards come from. In a class, what it has opened so far, beginning with
 * where it is now. Otherwise what is known out of any deck, and new cards out
 * of the one practised last, beginning with the lessons picked in it.
 *
 * `decks` in the order they are listed.
 */
export function sourcesOf(room: Classroom | null, decks: DeckDetail[], choice: PracticeChoice | null): Source[] {
  if (room) {
    const now = (room.current ?? []).filter((study) => study.available);
    const open = [...now, ...room.studies.filter((study) => study.available)].flatMap((study): Source[] => {
      const deck = decks.find((one) => one.id === study.deck_id);
      if (!deck) return [];
      const startWith = now.filter((one) => one.deck_id === deck.id).flatMap((one) => one.lesson_keys ?? []);
      const parts: Source['pool'][] = [
        ...(study.lesson_keys?.length ? [{ lessonKeys: study.lesson_keys }] : []),
        ...(study.characters?.length ? [{ characters: study.characters }] : []),
      ];
      return (parts.length ? parts : [undefined]).map((pool) => ({ deck, pool, introduces: true, startWith }));
    });
    if (open.length) return open;
    return classDecks(decks, room).map((deck) => ({ deck, introduces: true }));
  }
  const last = startingDeck(decks, choice);
  return decks.map((deck) => ({
    deck,
    introduces: deck.id === last?.id,
    startWith: choice?.decks?.[deck.id]?.lessons ?? undefined,
  }));
}
