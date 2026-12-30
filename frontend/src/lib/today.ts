import type { CardExercise, Exercise } from '../exercises/base';
import { drawKanji } from '../exercises/cards';
import { refOf, type Item } from '../exercises/items';
import { CARDS } from '../exercises/registry';
import type { FlashCard } from '../offline/cards';
import { RETENTION, retrievability } from '../offline/fsrs';
import { sample, type PoolOptions } from '../offline/generators';
import { localDay } from '../offline/garden';
import type { Classroom, ClassStudy, DeckDetail, VocabItem } from '../types';
import { activeUnits, beforeStart, type Learning } from './deckUnits';
import { classDecks, ownDecksUnder } from './focus';
import { wordLesson } from './lessons';
import type { ClassDecksChoice } from './preferences';
import { daysSince, stateKey, type ItemState, type Schedule } from './schedule';

/**
 * Which flash cards to look at now.
 *
 * What is waiting is never a debt (PRINCIPLES.md, 9): a set is as big as the
 * learner chose, after two months away as after a day, starts with what is best remembered, and nobody
 * is told how many cards were left out of it. So nothing here returns a count.
 */

/** How many a set has until the learner says otherwise. */
export const DEFAULT_SIZE = 10;
/** The same for the small ones beside today's: new, tricky and drawn cards. */
export const SMALL_SIZE = 5;

/** As few cards as make a day count, which a set always tries to have. */
export const SMALLEST = 5;
/** New cards take at most this share of a set, and only places nothing waits for. */
const NEW_SHARE = 0.3;
/** Days a meaning must hold before the word itself is asked for (PRINCIPLES.md, 6). */
const RECALL_AFTER = 7;
/** Days the writing of a kanji must hold before it is drawn from memory. */
const FROM_MEMORY_AFTER = 7;
/**
 * Below this, in days, the last drawing of a kanji was forgotten ("Not yet"
 * leaves a memory of under a day): its outline comes back, however well the
 * kanji is known otherwise.
 */
const DRAWING_SLIPPED = 1;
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
  /** Kanji that are never new, nor the words under them: the learner starts after them. */
  skips?: ReadonlySet<string>;
  /** New cards of a lower one come first, whatever lesson they are in. */
  rank?: number;
};

export type Deal = {
  sources: Source[];
  schedule: Schedule;
  language: string | null;
  size: number;
  now: number;
  utcOffsetMinutes?: number;
};

/** Something to ask: about what, in which exercise, out of which deck. */
export type Picked<E extends Exercise = Exercise> = { deckId: string; exercise: E; item: Item };

type Known<E extends Exercise> = { card: Picked<E>; state: ItemState; recall: number };
type Hand<E extends Exercise> = { waiting: Known<E>[]; ahead: Known<E>[]; fresh: Picked<E>[]; known: Known<E>[] };

const wordItem = (word: VocabItem): Item => ({ type: 'word', id: word.id, word });

/** What an exercise can ask out of a deck; nothing when that is too little to make one. */
/** The parts of its deck a class's study covers; one undefined pool is the whole deck. */
function poolsOf(study: ClassStudy): Source['pool'][] {
  const parts: Source['pool'][] = [
    ...(study.lesson_keys?.length ? [{ lessonKeys: study.lesson_keys }] : []),
    ...(study.characters?.length ? [{ characters: study.characters }] : []),
  ];
  return parts.length ? parts : [undefined];
}

function itemsOf(exercise: Exercise, deck: DeckDetail, pool: PoolOptions): Item[] {
  const items = exercise.selfGraded ? exercise.pool(deck, pool) : exercise.pool(deck, pool).map(wordItem);
  return items.length >= exercise.minWords ? items : [];
}

/**
 * Everything that could be asked, sorted into what is what. Several exercises
 * (the cards of today) ask about the same items, by turns; one alone goes on
 * from what the learner has met in any other before it brings something new.
 */
function sortOut<E extends Exercise>({ sources, schedule, language, now, utcOffsetMinutes }: Deal, exercises: readonly E[]): Hand<E> {
  const offset = utcOffsetMinutes ?? -new Date(now).getTimezoneOffset();
  const states = new Map(schedule.states.map((state) => [stateKey(state.item, state.skill), state]));
  const seenToday = new Set(
    schedule.states
      .filter((state) => localDay(Date.parse(state.last_reviewed_at), offset) === localDay(now, offset))
      .map((state) => state.item),
  );

  const studied = new Set(schedule.states.map((state) => state.item));
  const alone = exercises.length === 1;

  const known: Known<E>[] = [];
  const fresh: { card: Picked<E>; place: number[] }[] = [];
  const further: Picked<E>[] = [];
  const met: Picked<E>[] = [];
  const taken = new Set<string>();
  for (const { deck, pool, introduces, startWith, skips, rank = 0 } of sources) {
    const lessons = new Map((deck.lessons ?? []).map((lesson, place) => [lesson.key, place]));
    const teachesAt = new Map(deck.entries.flatMap((entry, place) => entry.vocab.map((word) => [word.id, { entry, place }] as const)));
    const entryAt = new Map(deck.entries.map((entry, place) => [entry, place]));
    for (const item of itemsOf(exercises[0], deck, { ...pool, language })) {
      const ref = refOf(item);
      if (taken.has(ref)) continue;
      taken.add(ref);
      if (seenToday.has(ref)) continue;

      const cardOf = (exercise: E): Picked<E> => ({ deckId: deck.id, exercise, item });
      const meaning = states.get(stateKey(ref, 'meaning'));
      let isNew = introduces;
      for (const exercise of exercises) {
        const state = states.get(stateKey(ref, exercise.skill));
        if (state) {
          isNew = false;
          known.push({ card: cardOf(exercise), state, recall: retrievability(state, daysSince(state, now)) });
        } else if (exercise.skill !== 'meaning' && meaning && meaning.stability >= RECALL_AFTER) {
          further.push(cardOf(exercise));
          if (alone) isNew = false;
        } else if (alone && studied.has(ref)) {
          met.push(cardOf(exercise));
          isNew = false;
        }
      }
      if (!isNew) continue;

      const { entry, place } = item.type === 'word' ? teachesAt.get(item.id)! : { entry: item.entry, place: entryAt.get(item.entry)! };
      const lesson = item.type === 'word' ? wordLesson(entry, item.word) : (entry.lesson ?? null);
      const level = item.type === 'word' ? (item.word.level ?? 0) : 0;
      // Its kanji are not taught yet, or known from elsewhere.
      if (level > 1 || skips?.has(entry.kanji)) continue;
      fresh.push({
        card: cardOf(exercises[0]),
        place: [
          rank,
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
    fresh: alone ? [...further, ...met, ...fresh.map(({ card }) => card)] : alternate(fresh.map(({ card }) => card), further),
  };
}

/** New items and new questions about known ones, by turns, so neither holds up the other. */
function alternate<T>(a: T[], b: T[]): T[] {
  return Array.from({ length: Math.max(a.length, b.length) }, (_, place) => [a[place], b[place]])
    .flat()
    .filter((one) => one !== undefined);
}

/** Cards into a set, one per word or kanji, until it is full. */
class Hands<E extends Exercise = CardExercise> {
  readonly cards: Picked<E>[] = [];
  private readonly items = new Set<string>();

  add(cards: Picked<E>[], upTo: number): void {
    for (const card of cards) {
      if (this.cards.length >= upTo) return;
      const ref = refOf(card.item);
      if (this.items.has(ref)) continue;
      this.items.add(ref);
      this.cards.push(card);
    }
  }
}

/** Today's set, of cards unless told another exercise. Empty when there is nothing to show at all. */
export function todaySet(deal: Deal): FlashCard[];
export function todaySet<E extends Exercise>(deal: Deal, exercises: readonly E[]): Picked<E>[];
export function todaySet(deal: Deal, exercises: readonly Exercise[] = CARDS): Picked[] {
  const { waiting, ahead, fresh } = sortOut(deal, exercises);
  const { size } = deal;
  const hand = new Hands<Exercise>();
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
  hand.add(sortOut(deal, CARDS).fresh.filter((card) => card.exercise.skill === 'meaning'), deal.size);
  return hand.cards;
}

/** A few that keep slipping, the hardest first. */
export function trickySet(deal: Deal): FlashCard[];
export function trickySet<E extends Exercise>(deal: Deal, exercises: readonly E[]): Picked<E>[];
export function trickySet(deal: Deal, exercises: readonly Exercise[] = CARDS): Picked[] {
  const hand = new Hands<Exercise>();
  const tricky = sortOut(deal, exercises).known.filter(({ state }) => state.lapses > 0 || state.difficulty >= TRICKY);
  tricky.sort((a, b) => b.state.difficulty - a.state.difficulty);
  hand.add(tricky.map((one) => one.card), deal.size);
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
  const known: Known<CardExercise>[] = [];
  const fresh: FlashCard[] = [];
  for (const { deck, pool, introduces, skips } of sources) {
    for (const item of drawKanji.pool(deck, { ...pool, language })) {
      const card = { deckId: deck.id, exercise: drawKanji, item };
      const state = written.get(refOf(item));
      if (!state) {
        if ((introduces && !skips?.has(item.id)) || studied.has(refOf(item))) fresh.push(card);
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

/**
 * Every kanji of the decks being learned, which may be asked to be drawn
 * before the next sync; other decks only bring back what was drawn already.
 */
export function drawableKanji({ sources, language }: Pick<Deal, 'sources' | 'language'>): string[] {
  const kanji = sources
    .filter((source) => source.introduces)
    .flatMap(({ deck, pool }) => drawKanji.pool(deck, { ...pool, language }).map((item) => item.id));
  return [...new Set(kanji)];
}

/**
 * The cards that are drawn, each with its outline while the kanji is not known
 * well: until writing it holds for a week, or, a kanji known that long in
 * another way (its meaning, its readings), from the start, unless its last
 * drawing slipped. The outline stays a tap away on the pad either way.
 */
export function withOutlines(cards: FlashCard[], { states }: Schedule): FlashCard[] {
  const writing = new Map<string, number>();
  const otherwise = new Map<string, number>();
  for (const state of states) {
    const into = state.skill === drawKanji.skill ? writing : otherwise;
    into.set(state.item, Math.max(into.get(state.item) ?? 0, state.stability));
  }
  const firm = (item: string) => {
    const drawn = writing.get(item);
    if (drawn !== undefined && drawn >= FROM_MEMORY_AFTER) return true;
    return (otherwise.get(item) ?? 0) >= FROM_MEMORY_AFTER && (drawn === undefined || drawn >= DRAWING_SLIPPED);
  };
  return cards.map((card) => (card.exercise.drawn ? { ...card, outline: !firm(refOf(card.item)) } : card));
}

/** Every deck there is to look things up in, whatever is being studied for, and what decides that. */
export type Library = Omit<Deal, 'sources'> & { decks: DeckDetail[]; room: Classroom | null; learning: Learning };

/**
 * Some of these items, named as `refOf` does: least remembered first, those
 * answered today after the rest. One the exercise cannot ask is asked through
 * its relative: a kanji through a word listed under it, a word through its kanji.
 */
export function itemsSet<E extends Exercise>(
  wanted: readonly string[],
  exercises: readonly E[],
  { decks, schedule, language, size, now, utcOffsetMinutes }: Omit<Library, 'room' | 'learning'>,
): Picked<E>[] {
  const offset = utcOffsetMinutes ?? -new Date(now).getTimezoneOffset();
  const states = new Map(schedule.states.map((state) => [stateKey(state.item, state.skill), state]));
  const seenToday = new Set(
    schedule.states
      .filter((state) => localDay(Date.parse(state.last_reviewed_at), offset) === localDay(now, offset))
      .map((state) => state.item),
  );

  type Option = { card: Picked<E>; today: boolean; recall: number };
  /** The least known of an item's questions; the word itself only once its meaning holds (PRINCIPLES.md, 6). */
  const optionFor = (deckId: string, item: Item): Option => {
    const ref = refOf(item);
    const meaning = states.get(stateKey(ref, 'meaning'));
    const asked = exercises.filter(
      (one, place) => place === 0 || states.has(stateKey(ref, one.skill)) || (meaning && meaning.stability >= RECALL_AFTER),
    );
    const [best] = asked
      .map((exercise) => {
        const state = states.get(stateKey(ref, exercise.skill));
        return { exercise, recall: state ? retrievability(state, daysSince(state, now)) : 0 };
      })
      .sort((a, b) => a.recall - b.recall);
    return { card: { deckId, exercise: best.exercise, item }, today: seenToday.has(ref), recall: best.recall };
  };
  const byNeed = (a: Option, b: Option) => Number(a.today) - Number(b.today) || a.recall - b.recall;

  const askable = new Map<string, { deckId: string; item: Item }>();
  const wordsUnder = new Map<string, Set<string>>();
  const surfaces = new Map<string, string>();
  for (const deck of decks) {
    for (const item of itemsOf(exercises[0], deck, { language })) {
      // By its row too: it may have been named before it had a KanjiBase id.
      for (const ref of [refOf(item), `${item.type}:${item.id}`]) if (!askable.has(ref)) askable.set(ref, { deckId: deck.id, item });
    }
    for (const entry of deck.entries) {
      const under = wordsUnder.get(entry.kanji) ?? new Set<string>();
      wordsUnder.set(entry.kanji, under);
      for (const word of entry.vocab) {
        under.add(refOf(wordItem(word)));
        for (const ref of [refOf(wordItem(word)), `word:${word.id}`]) surfaces.set(ref, word.surface);
      }
    }
  }
  const relatives = (ref: string): string[] =>
    ref.startsWith('kanji:')
      ? [...(wordsUnder.get(ref.slice('kanji:'.length)) ?? [])]
      : [...(surfaces.get(ref) ?? '')].map((char) => `kanji:${char}`);
  const optionsOf = (refs: string[]): Option[] =>
    refs.flatMap((ref) => {
      const found = askable.get(ref);
      return found ? [optionFor(found.deckId, found.item)] : [];
    });

  const options = wanted.flatMap((ref) => {
    const itself = optionsOf([ref]);
    return itself.length ? itself : optionsOf(relatives(ref)).sort(byNeed).slice(0, 1);
  });
  const hand = new Hands<E>();
  hand.add(options.sort(byNeed).map((option) => option.card), size);
  return hand.cards;
}

/** Every word and kanji being studied for, named as `refOf` does. */
export function refsIn({ sources, language }: Pick<Deal, 'sources' | 'language'>): Set<string> {
  return new Set(sources.flatMap(({ deck, pool }) => itemsOf(CARDS[0], deck, { ...pool, language }).map(refOf)));
}

/** Whether a set of cards was looked at today. */
export function doneToday(schedule: Schedule, now: number, utcOffsetMinutes = -new Date(now).getTimezoneOffset()): boolean {
  return (
    schedule.last_cards_at !== null &&
    localDay(Date.parse(schedule.last_cards_at), utcOffsetMinutes) === localDay(now, utcOffsetMinutes)
  );
}

/** Whether today's set, in the exercises chosen for it, is done: of a graded one, as much as makes a day count. */
export function reviewDone(
  exercises: readonly Exercise[],
  schedule: Schedule,
  now: number,
  utcOffsetMinutes = -new Date(now).getTimezoneOffset(),
): boolean {
  if (exercises[0].selfGraded) return doneToday(schedule, now, utcOffsetMinutes);
  const today = localDay(now, utcOffsetMinutes);
  const answered = schedule.states.filter(
    (state) => state.skill === exercises[0].skill && localDay(Date.parse(state.last_reviewed_at), utcOffsetMinutes) === today,
  );
  return answered.length >= SMALLEST;
}

/**
 * Where cards come from. In a class, what it has opened so far, beginning with
 * where it is now; the learner's own decks under it bring back what is known in
 * them, but no new cards, as they are not what it studies. Nor do the units
 * before where they start in a public class: those are known already. Otherwise what is
 * known out of any deck, and new cards out of the decks the learner has active,
 * from the kanji they start with. Nothing new before they have been asked.
 *
 * `decks` in the order they are listed.
 */
export function sourcesOf(
  room: Classroom | null,
  decks: DeckDetail[],
  own: ClassDecksChoice | null = null,
  learning: Learning = { order: null, active: null },
): Source[] {
  if (room) {
    const mine = ownDecksUnder(decks, room, own).map((deck): Source => ({ deck, introduces: false }));
    const now = (room.current ?? []).filter((study) => study.available);
    const studied = room.studies.filter((study) => study.available);
    const known = studied.filter((study) => study.before_start).flatMap((study): Source[] => {
      const deck = decks.find((one) => one.id === study.deck_id);
      return deck ? poolsOf(study).map((pool) => ({ deck, pool, introduces: false })) : [];
    });
    const open = [...now, ...studied.filter((study) => !study.before_start)].flatMap((study): Source[] => {
      const deck = decks.find((one) => one.id === study.deck_id);
      if (!deck) return [];
      const startWith = now.filter((one) => one.deck_id === deck.id).flatMap((one) => one.lesson_keys ?? []);
      return poolsOf(study).map((pool) => ({ deck, pool, introduces: true, startWith }));
    });
    if (open.length) return [...open, ...known, ...mine];
    return [...classDecks(decks, room).map((deck) => ({ deck, introduces: true })), ...mine];
  }
  const orderId = learning.order?.deck_id;
  const active = learning.order ? activeUnits(decks, learning) : [];
  const introducing = [...new Set(active.map((unit) => unit.deck))].map((deck, rank): Source => {
    const lessons = active.flatMap((unit) => (unit.deck === deck && unit.lesson ? [unit.lesson.key] : []));
    return {
      deck,
      introduces: true,
      rank,
      pool: lessons.length ? { lessonKeys: lessons } : undefined,
      skips: deck.id === orderId ? beforeStart(deck, learning.order?.start) : undefined,
    };
  });
  return [...introducing, ...decks.map((deck): Source => ({ deck, introduces: false }))];
}
