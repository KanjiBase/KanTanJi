import { useCallback, useEffect, useRef, useState } from 'react';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useSync } from '../context/SyncContext';
import { exercisesFor, getExercise } from '../exercises/registry';
import { useI18n } from '../i18n';
import { keepStrokes } from '../api/strokes';
import type { CardExercise } from '../exercises/base';
import { pickSet } from '../lib/practiceSet';
import { chosenSet, DEFAULT_SIZE, drawSet, newSet, SMALLEST, todaySet, withOutlines } from '../lib/today';
import { cardsOperation, type FlashCard, type RatedCard } from '../offline/cards';
import type { Rating } from '../offline/fsrs';
import { cardsCompleteDay } from '../offline/garden';
import type { WordChoice } from '../offline/generators';
import { enqueue, operation } from '../offline/outbox';
import { cardsPayout } from '../offline/payout';
import { keepPractice, readSchedule } from '../offline/schedule';
import { deckToShow, useDeal } from './useDeal';

/**
 * Which cards to look at: `today` unless said otherwise; `custom` names a deck
 * and an exercise, `items` what to ask. Without a `mode`, the cards by turns.
 */
export type CardSet = {
  set?: 'today' | 'new' | 'tricky' | 'draw' | 'custom' | 'items';
  size?: number;
  deckId?: string;
  mode?: string;
  items?: string[];
  lessonKeys?: string[];
  maxLevel?: number;
  labels?: string[];
  words?: WordChoice;
};

const cardsFor = (mode: string | undefined): CardExercise[] => {
  const cards = exercisesFor(mode).filter((one): one is CardExercise => one.selfGraded);
  return cards.length ? cards : cardsFor(undefined);
};

/** What a set brought, for the page that ends it. Nothing about how well it went. */
export type CardsDone = { count: number; bamboo: number; completedDay: boolean };

/**
 * One set of flash cards: dealt once, rated card by card, and handed in when it
 * ends, is stopped, or the page is left. What was rated always counts.
 */
export function useCardSession({ set = 'today', size = DEFAULT_SIZE, ...custom }: CardSet) {
  const read = useDeal();
  const { isAuthenticated } = useAuth();
  const { meaningLanguage } = useI18n();
  const { requestSync } = useSync();
  const { rules, streak } = useGarden();
  const chosen = JSON.stringify(custom);
  const { mode } = custom;

  const [cards, setCards] = useState<FlashCard[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [index, setIndex] = useState(0);
  const [done, setDone] = useState<CardsDone | null>(null);
  const [hasMore, setHasMore] = useState(false);
  //-- Another round is always one of today, whatever the first was.
  const [round, setRound] = useState(0);

  const rated = useRef<RatedCard[]>([]);
  const startedAt = useRef('');
  //-- Nothing is rated any more once the set is being handed in.
  const closed = useRef(true);
  const live = useRef({ isAuthenticated, meaningLanguage, rules, streak, requestSync, read });
  live.current = { isAuthenticated, meaningLanguage, rules, streak, requestSync, read };

  const file = useCallback(async (): Promise<CardsDone> => {
    const { isAuthenticated: signedIn, rules: pays, streak: before, meaningLanguage: language } = live.current;
    const handed = rated.current;
    rated.current = [];
    const count = handed.length;
    if (count === 0) return { count, bamboo: 0, completedDay: false };
    const fields = cardsOperation(handed, {
      language,
      startedAt: startedAt.current,
      completedAt: new Date().toISOString(),
    });
    if (signedIn) {
      await enqueue('practice.finished', fields);
      live.current.requestSync();
    } else {
      await keepPractice([operation('practice.finished', fields)]);
    }
    return {
      count,
      bamboo: signedIn ? cardsPayout(before.todayCards, count, pays) : 0,
      completedDay: signedIn && cardsCompleteDay(before.todayCards, count, pays),
    };
  }, []);

  const ready = read !== null;
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setCards(null);
    setFailed(false);
    setIndex(0);
    setDone(null);
    setHasMore(false);
    (async () => {
      try {
        const kind = round > 0 ? 'today' : set;
        const { deckId, mode, items, lessonKeys, maxLevel, labels, words } = JSON.parse(chosen) as CardSet;
        let dealt: FlashCard[];
        const exercise = mode ? getExercise(mode) : undefined;
        if (kind === 'custom' && deckId && exercise?.selfGraded) {
          const deck = await deckToShow(deckId);
          const pool = { lessonKeys, maxLevel, labels, ...words };
          dealt = chosenSet(exercise, { deck, pool }, live.current.meaningLanguage, size);
        } else {
          const deal = await live.current.read!(size);
          dealt =
            kind === 'new' ? newSet(deal)
            : kind === 'draw' ? drawSet({ ...deal, size: SMALLEST })
            : pickSet(kind === 'custom' ? 'today' : kind, cardsFor(round > 0 && set !== 'today' ? undefined : mode), deal, items);
        }
        dealt = withOutlines(dealt, await readSchedule());
        const drawn = dealt.filter((card) => card.exercise.drawn).map((card) => card.item.id);
        // Ahead of time only; the pad asks for its own and says when it has none.
        if (drawn.length) void keepStrokes(drawn).catch(() => undefined);
        if (cancelled) return;
        startedAt.current = new Date().toISOString();
        closed.current = false;
        setCards(dealt);
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();
    return () => {
      cancelled = true;
    };
    // A sync that brings a new deck or language must not deal the cards again.
  }, [ready, set, size, chosen, round]);

  // Leaving the page is stopping.
  useEffect(() => () => void file(), [file]);

  const finish = useCallback(async () => {
    if (closed.current) return;
    closed.current = true;
    const outcome = await file();
    setDone(outcome);
    if (live.current.read) setHasMore(todaySet(await live.current.read(size), cardsFor(set === 'today' ? mode : undefined)).length > 0);
  }, [file, size, set, mode]);

  const card = done ? null : (cards?.[index] ?? null);
  const rate = useCallback(
    (rating: Rating) => {
      if (!card || !cards || closed.current || rated.current.length > index) return;
      rated.current.push({ card, rating });
      if (index + 1 < cards.length) setIndex(index + 1);
      else void finish();
    },
    [card, cards, index, finish],
  );

  return {
    status: failed ? ('error' as const) : cards === null ? ('loading' as const) : cards.length === 0 ? ('empty' as const) : ('ready' as const),
    card,
    position: index,
    total: cards?.length ?? 0,
    rate,
    stop: finish,
    done,
    hasMore,
    more: useCallback(() => setRound((current) => current + 1), []),
  };
}
