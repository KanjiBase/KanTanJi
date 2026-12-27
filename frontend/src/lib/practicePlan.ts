import type { Exercise, Skill } from '../exercises/base';
import { refOf, type Item } from '../exercises/items';
import { DEFAULT_MODE, getExercise } from '../exercises/registry';
import { retrievability } from '../offline/fsrs';
import { shuffle, type PoolOptions } from '../offline/generators';
import type { Classroom, DeckDetail, VocabItem } from '../types';
import { activeUnits, type Learning } from './deckUnits';
import { classStudies } from './focus';
import { LEARNED, levelOf } from './memory';
import type { PracticeChoice, PracticeSetup, UnitRef } from './preferences';
import { daysSince, stateKey, type Schedule } from './schedule';
import type { Picked } from './today';

/**
 * A practice put together by hand: which exercises, out of which decks, how
 * many. The same for one started now, remembered, or saved under a name.
 */

/** The server's limit too (`MAX_SET` in `backend/app/models/preference.py`). */
export const MAX_SET = 200;
export const MAX_SETUPS = 30;
/** How many decks the server takes in one session. */
const MAX_DECKS = 20;

export const clampCount = (count: number): number => Math.min(MAX_SET, Math.max(1, Math.round(count) || 1));

/** What the class has open, to tell when it goes on. */
export const classCovers = (room: Classroom | null): string[] | null =>
  room &&
  (room.current?.length ? room.current : classStudies(room)).flatMap((study) => [
    study.deck_id,
    ...(study.lesson_keys ?? []).map((key) => `${study.deck_id}#${key}`),
    ...(study.characters ?? []).map((kanji) => `${study.deck_id}/${kanji}`),
  ]);

/**
 * The setup to open with: the one used last, whose decks give way to what the
 * class is at once the class has gone on.
 */
export function setupToOpen(saved: (PracticeChoice & { mode?: string | null }) | null, room: Classroom | null): PracticeSetup {
  const fallback: PracticeSetup = {
    exercises: [saved?.mode && getExercise(saved.mode) ? saved.mode : DEFAULT_MODE],
    decks: room ? 'class' : 'active',
    count: 10,
  };
  if (!saved?.setup) return fallback;
  const exercises = saved.setup.exercises.filter((key) => getExercise(key)?.offline);
  const movedOn = room !== null && JSON.stringify(saved.class_covers ?? null) !== JSON.stringify(classCovers(room));
  return { ...saved.setup, exercises: exercises.length ? exercises : fallback.exercises, decks: movedOn ? 'class' : saved.setup.decks };
}

/** One deck of a plan, each once, with the part of it in play. */
export type PlanSource = { deck: DeckDetail; pool: Pick<PoolOptions, 'lessonKeys' | 'characters'> };
export type PlanContext = { decks: DeckDetail[]; room: Classroom | null; learning: Learning; schedule?: Schedule };

/** Words picked by what they are rather than by deck: known ones, all one's own, all of KanjiBase's. */
export type DeckFilter = 'known' | 'mine' | 'kanjibase';
export const DECK_FILTERS: readonly DeckFilter[] = ['known', 'mine', 'kanjibase'];
export const isDeckFilter = (decks: PracticeSetup['decks']): decks is DeckFilter =>
  typeof decks === 'string' && (DECK_FILTERS as readonly string[]).includes(decks);

/** The decks a filter looks in, whole: a built deck only repeats words of these. */
function filtered(filter: DeckFilter, decks: DeckDetail[]): PlanSource[] {
  const mine = (deck: DeckDetail) => deck.kind === 'personal' && deck.is_owner;
  const theirs = (deck: DeckDetail) => deck.kind === 'library';
  const wanted = filter === 'mine' ? mine : filter === 'kanjibase' ? theirs : (deck: DeckDetail) => mine(deck) || theirs(deck);
  return decks.filter(wanted).map((deck) => ({ deck, pool: {} }));
}

/** What the learner knows: met, and remembered for two days or more (`lib/memory.ts`, step 1). */
const knownItems = (schedule: Schedule | undefined): Set<string> =>
  new Set((schedule?.states ?? []).filter((state) => levelOf(state.stability) >= LEARNED).map((state) => state.item));

/** The decks chosen, as they are now. A part of a deck and the whole of it are the whole. */
export function sourcesOfPlan({ decks: chosen }: Pick<PracticeSetup, 'decks'>, { decks, room, learning }: PlanContext): PlanSource[] {
  if (isDeckFilter(chosen)) return filtered(chosen, decks);
  if (chosen === 'class') {
    const studies = room ? (room.current?.length ? room.current : classStudies(room)) : [];
    const sources = new Map<string, PlanSource>();
    for (const study of studies) {
      const deck = decks.find((one) => one.id === study.deck_id);
      if (!deck || !study.available || sources.has(deck.id)) continue;
      const known = new Map((deck.lessons ?? []).map((lesson) => [lesson.key, lesson.kanji]));
      const lessons = (study.lesson_keys ?? []).filter((key) => known.has(key));
      // By kanji too, it is one choice of kanji: those of its lessons with them.
      const pool = study.characters?.length
        ? { characters: [...new Set([...lessons.flatMap((key) => known.get(key)!), ...study.characters])] }
        : lessons.length
          ? { lessonKeys: lessons }
          : {};
      sources.set(deck.id, { deck, pool });
    }
    return [...sources.values()];
  }
  const refs: UnitRef[] = chosen === 'active' ? activeUnits(decks, learning).map((unit) => unit.ref) : chosen;
  return [...new Set(refs.map((ref) => ref.deck_id))].flatMap((id) => {
    const deck = decks.find((one) => one.id === id);
    if (!deck) return [];
    const parts = refs.filter((ref) => ref.deck_id === id).map((ref) => ref.lesson);
    if (parts.includes(null)) return [{ deck, pool: {} }];
    const lessons = parts.filter((key) => (deck.lessons ?? []).some((lesson) => lesson.key === key)) as string[];
    return lessons.length ? [{ deck, pool: { lessonKeys: lessons } }] : [];
  });
}

export const exercisesOf = ({ exercises }: Pick<PracticeSetup, 'exercises'>): Exercise[] =>
  exercises.flatMap((key) => getExercise(key) ?? []).filter((exercise) => exercise.offline);

type Askable = { deckId: string; item: Item; exercises: Exercise[] };

/** Every word and kanji the setup can ask, each once, with the exercises that can ask it. */
export function askable(setup: PracticeSetup, context: PlanContext, language: string | null): Askable[] {
  const found = new Map<string, Askable>();
  const known = setup.decks === 'known' ? knownItems(context.schedule) : null;
  for (const { deck, pool } of sourcesOfPlan(setup, context).slice(0, MAX_DECKS)) {
    const own = new Map<string, Askable>();
    for (const exercise of exercisesOf(setup)) {
      const options = { ...pool, maxLevel: setup.readable ? 0 : undefined, labels: setup.labels?.length ? setup.labels : undefined, language };
      const items = exercise.selfGraded
        ? exercise.pool(deck, options)
        : exercise.pool(deck, options).map((word: VocabItem): Item => ({ type: 'word', id: word.id, word }));
      if (items.length < exercise.minWords) continue;
      for (const item of items) {
        const ref = refOf(item);
        if (found.has(ref) || (known && !known.has(ref))) continue;
        const one = own.get(ref) ?? { deckId: deck.id, item, exercises: [] };
        one.exercises.push(exercise);
        own.set(ref, one);
      }
    }
    for (const [ref, one] of own) found.set(ref, one);
  }
  return [...found.values()];
}

/** How many questions there can be at most. */
export const mostQuestions = (setup: PracticeSetup, items: Askable[]): number =>
  setup.every ? items.reduce((total, one) => total + one.exercises.length, 0) : items.length;

/**
 * The questions of a session, mixed. Each word is asked in the exercise whose
 * skill it is known least in, by turns where that makes no difference; or,
 * when the learner wants, in every one.
 */
export function dealPlan(
  setup: PracticeSetup,
  context: PlanContext,
  { schedule, language, now }: { schedule: Schedule; language: string | null; now: number },
): Picked[] {
  const items = shuffle(askable(setup, context, language));
  const count = clampCount(setup.count);
  if (setup.every) {
    const all = items.flatMap(({ deckId, item, exercises }) => exercises.map((exercise) => ({ deckId, item, exercise })));
    return shuffle(all.slice(0, count));
  }
  const states = new Map(schedule.states.map((state) => [stateKey(state.item, state.skill), state]));
  const recall = (ref: string, skill: Skill): number => {
    const state = states.get(stateKey(ref, skill));
    return state ? retrievability(state, daysSince(state, now)) : 0;
  };
  const turns = new Map<string, number>();
  return items.slice(0, count).map(({ deckId, item, exercises }) => {
    const ref = refOf(item);
    const [exercise] = [...exercises].sort(
      (a, b) => recall(ref, a.skill) - recall(ref, b.skill) || (turns.get(a.key) ?? 0) - (turns.get(b.key) ?? 0),
    );
    turns.set(exercise.key, (turns.get(exercise.key) ?? 0) + 1);
    return { deckId, item, exercise };
  });
}

/** Exercises chosen together: one that cannot be mixed is alone, and picking it, or beside it, says so. */
export function toggleExercise(chosen: string[], key: string): string[] {
  if (chosen.includes(key)) return chosen.length > 1 ? chosen.filter((one) => one !== key) : chosen;
  if (!getExercise(key)?.mixable) return [key];
  return [...chosen.filter((one) => getExercise(one)?.mixable), key];
}
