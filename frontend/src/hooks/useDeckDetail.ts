import { useEffect, useState } from 'react';

import { fetchDeck } from '../api/decks';
import type { DeckDetail } from '../types';

/** A deck with everything in it; `null` until it is read. */
export function useDeckDetail(deckId: string | null): DeckDetail | null {
  const [deck, setDeck] = useState<DeckDetail | null>(null);
  useEffect(() => {
    if (!deckId) return;
    let cancelled = false;
    fetchDeck(deckId)
      .then((read) => (cancelled ? undefined : setDeck(read)))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [deckId]);
  return deck?.id === deckId ? deck : null;
}
