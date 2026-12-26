import { useCallback, useEffect, useRef } from 'react';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { cardsOperation, type RatedCard } from '../offline/cards';
import { cardsCompleteDay } from '../offline/garden';
import { enqueue, operation } from '../offline/outbox';
import { cardsPayout } from '../offline/payout';
import { keepPractice } from '../offline/schedule';

/** What a set brought, for the page that ends it. Nothing about how well it went. */
export type CardsDone = { count: number; bamboo: number; completedDay: boolean };

/**
 * Flash cards as they are rated, handed in together when their set ends, is
 * stopped, or the page is left: what was rated always counts.
 */
export function useCardHandIn() {
  const { isAuthenticated } = useAuth();
  const { meaningLanguage } = useI18n();
  const { requestSync } = useSync();
  const { rules, streak } = useGarden();
  const rated = useRef<RatedCard[]>([]);
  const startedAt = useRef('');
  const live = useRef({ isAuthenticated, meaningLanguage, rules, streak, requestSync });
  live.current = { isAuthenticated, meaningLanguage, rules, streak, requestSync };

  const begin = useCallback(() => {
    startedAt.current = new Date().toISOString();
  }, []);
  const rate = useCallback((card: RatedCard) => {
    rated.current.push(card);
  }, []);
  const file = useCallback(async (): Promise<CardsDone> => {
    const { isAuthenticated: signedIn, rules: pays, streak: before, meaningLanguage: language } = live.current;
    const handed = rated.current;
    rated.current = [];
    const count = handed.length;
    if (count === 0) return { count, bamboo: 0, completedDay: false };
    const fields = cardsOperation(handed, { language, startedAt: startedAt.current, completedAt: new Date().toISOString() });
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

  // Leaving the page is stopping.
  useEffect(() => () => void file(), [file]);
  return { begin, rate, file, rated };
}
