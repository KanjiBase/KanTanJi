import { useCallback } from 'react';

import { fetchDeck } from '../api/decks';
import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useI18n } from '../i18n';
import { sourcesOf, type Deal } from '../lib/today';
import { cachedDeckList, getOfflineDeck } from '../offline/cache';
import { readPreference } from '../offline/preferences';
import { readSchedule } from '../offline/schedule';
import type { DeckDetail } from '../types';

/**
 * Everything a set of cards is picked from, read from the device; `null` until
 * it is known which class is studied for.
 */
export function useDeal(): ((size: number) => Promise<Deal>) | null {
  const { user, isRestoring } = useAuth();
  const { focused } = useFocus();
  const { meaningLanguage } = useI18n();
  const userId = user?.id ?? null;

  const read = useCallback(
    async (size: number): Promise<Deal> => {
      const [list, schedule, choice] = await Promise.all([
        cachedDeckList(),
        readSchedule(),
        readPreference(`practice:${focused?.id ?? 'all'}` as const, userId),
      ]);
      const decks = await Promise.all((list ?? []).map((deck) => getOfflineDeck(deck.id)));
      const sources = sourcesOf(focused ?? null, decks.filter((deck): deck is DeckDetail => deck !== null), choice);
      return { sources, schedule, language: meaningLanguage, size, now: Date.now() };
    },
    [focused, meaningLanguage, userId],
  );
  return isRestoring || focused === undefined ? null : read;
}

/** One deck: the device's copy, or the server's when there is none yet. */
export const deckToShow = async (deckId: string): Promise<DeckDetail> =>
  (await getOfflineDeck(deckId)) ?? (await fetchDeck(deckId));
