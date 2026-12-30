import { useCallback, useEffect, useRef, useState } from 'react';

import { keepStrokes } from '../api/strokes';
import type { CardExercise } from '../exercises/base';
import { exercisesFor } from '../exercises/registry';
import { useI18n } from '../i18n';
import { dealPlan } from '../lib/practicePlan';
import { pickSet } from '../lib/practiceSet';
import type { PracticeSetup } from '../lib/preferences';
import { DEFAULT_SIZE, drawSet, newSet, todaySet, withOutlines } from '../lib/today';
import type { FlashCard } from '../offline/cards';
import type { Rating } from '../offline/fsrs';
import { readSchedule } from '../offline/schedule';
import { useCardHandIn, type CardsDone } from './useCardHandIn';
import { useDeal } from './useDeal';

/**
 * Which cards to look at: `today` unless said otherwise; `items` names what to
 * ask, and `plan` is a practice put together by hand. Without a `mode`, the
 * cards by turns.
 */
export type CardSet = {
  set?: 'today' | 'new' | 'tricky' | 'draw' | 'items' | 'plan';
  size?: number;
  mode?: string;
  items?: string[];
  plan?: PracticeSetup;
};

const cardsFor = (mode: string | undefined): CardExercise[] => {
  const cards = exercisesFor(mode).filter((one): one is CardExercise => one.selfGraded);
  return cards.length ? cards : cardsFor(undefined);
};

/**
 * One set of flash cards: dealt once, rated card by card, and handed in when it
 * ends, is stopped, or the page is left. What was rated always counts.
 */
export function useCardSession({ set = 'today', size = DEFAULT_SIZE, ...custom }: CardSet) {
  const read = useDeal();
  const { meaningLanguage } = useI18n();
  const { begin, rate: keep, file, rated } = useCardHandIn();
  const chosen = JSON.stringify(custom);
  const { mode } = custom;

  const [cards, setCards] = useState<FlashCard[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [index, setIndex] = useState(0);
  const [done, setDone] = useState<CardsDone | null>(null);
  const [hasMore, setHasMore] = useState(false);
  //-- Another round is always one of today, whatever the first was.
  const [round, setRound] = useState(0);

  //-- Nothing is rated any more once the set is being handed in.
  const closed = useRef(true);
  const live = useRef({ meaningLanguage, read });
  live.current = { meaningLanguage, read };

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
        const { mode, items, plan } = JSON.parse(chosen) as CardSet;
        const deal = await live.current.read!(size);
        let dealt: FlashCard[] =
          kind === 'plan' && plan
            ? dealPlan(plan, deal, { ...deal, language: live.current.meaningLanguage }).filter(
                (one): one is FlashCard => one.exercise.selfGraded,
              )
            : kind === 'new' ? newSet(deal)
            : kind === 'draw' ? drawSet(deal)
            : pickSet(kind === 'plan' ? 'today' : kind, cardsFor(round > 0 && set !== 'today' ? undefined : mode), deal, items);
        dealt = withOutlines(dealt, await readSchedule());
        const drawn = dealt.filter((card) => card.exercise.drawn).map((card) => card.item.id);
        // Ahead of time only; the pad asks for its own and says when it has none.
        if (drawn.length) void keepStrokes(drawn).catch(() => undefined);
        if (cancelled) return;
        begin();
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
  }, [ready, set, size, chosen, round, begin]);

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
      keep({ card, rating });
      if (index + 1 < cards.length) setIndex(index + 1);
      else void finish();
    },
    [card, cards, index, finish, keep, rated],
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
