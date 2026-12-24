import { useCallback } from 'react';

import { fetchDeck } from '../api/decks';
import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useI18n } from '../i18n';
import type { Deal, Library } from '../lib/today';
import { getOfflineDeck } from '../offline/cache';
import { readDeal } from '../offline/deal';
import type { DeckDetail } from '../types';

/**
 * Everything a set of cards is picked from, read from the device; `null` until
 * it is known which class is studied for.
 */
export function useDeal(): ((size: number) => Promise<Deal & Library>) | null {
  const { user, isRestoring } = useAuth();
  const { focused } = useFocus();
  const { meaningLanguage } = useI18n();
  const userId = user?.id ?? null;

  const read = useCallback(
    (size: number): Promise<Deal & Library> => readDeal(focused ?? null, { userId, language: meaningLanguage, size }),
    [focused, meaningLanguage, userId],
  );
  return isRestoring || focused === undefined ? null : read;
}

/** One deck: the device's copy, or the server's when there is none yet. */
export const deckToShow = async (deckId: string): Promise<DeckDetail> =>
  (await getOfflineDeck(deckId)) ?? (await fetchDeck(deckId));
