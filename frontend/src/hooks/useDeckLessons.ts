import { useEffect, useMemo, useState } from 'react';

import { fetchDeck } from '../api/decks';
import type { Lesson } from '../types';

/**
 * The lessons of these decks, by deck id; `keys` has just their keys. They come
 * with the deck itself, from the device without a connection. A deck that has
 * not been read (yet) is missing.
 */
export function useDeckLessons(deckIds: string[]): {
  lessons: Record<string, Lesson[]>;
  keys: Record<string, ReadonlySet<string>>;
} {
  const [lessons, setLessons] = useState<Record<string, Lesson[]>>({});
  const wanted = [...new Set(deckIds)].sort().join('\t');
  useEffect(() => {
    if (!wanted) return;
    let cancelled = false;
    for (const id of wanted.split('\t')) {
      fetchDeck(id)
        .then((deck) => {
          if (!cancelled) setLessons((current) => ({ ...current, [id]: deck.lessons ?? [] }));
        })
        .catch(() => undefined);
    }
    return () => {
      cancelled = true;
    };
  }, [wanted]);
  const keys = useMemo(
    () => Object.fromEntries(Object.entries(lessons).map(([id, list]) => [id, new Set(list.map(({ key }) => key))])),
    [lessons],
  );
  return { lessons, keys };
}
