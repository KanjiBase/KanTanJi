import { useEffect, useState } from 'react';

import { fetchDeckUsage, type DeckUsage } from '../api/decks';
import { togetherUsed } from '../lib/deckUsage';

/** What uses these decks, asked of the server; null until it has answered. */
export function useDeckUsage(deckIds: string[], onError: (error: unknown) => void): DeckUsage | null {
  const [known, setKnown] = useState<{ key: string; usage: DeckUsage } | null>(null);
  const key = deckIds.join();
  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    Promise.all(key.split(',').map(fetchDeckUsage))
      .then((answers) => !cancelled && setKnown({ key, usage: togetherUsed(answers) }))
      .catch((error) => !cancelled && onError(error));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return known?.key === key ? known.usage : null;
}
