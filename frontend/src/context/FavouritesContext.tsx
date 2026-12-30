import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';

import { onFavouritesPulled, readStarred, writeFavourite } from '../offline/favourites';
import { useAuth } from './AuthContext';
import { useSync } from './SyncContext';

type FavouritesValue = {
  /** The items starred (`exercises/items.ts`), the latest first; null until they are read. */
  starred: string[] | null;
  isStarred: (item: string) => boolean;
  /** Give an item a star, or take it off, here and on your other devices. */
  setStarred: (item: string, starred: boolean) => void;
};

const FavouritesContext = createContext<FavouritesValue | null>(null);

/** The learner's starred words and kanji, for every page that shows a star. */
export function FavouritesProvider({ children }: { children: React.ReactNode }) {
  const { user, isRestoring } = useAuth();
  const { requestSync } = useSync();
  const userId = user?.id ?? null;
  const [loaded, setLoaded] = useState<{ userId: string | null; items: string[] } | null>(null);
  const account = useRef(userId);
  account.current = userId;
  //-- Counts the learner's own changes: one made while the list is being read is newer than it.
  const changes = useRef(0);

  const read = useCallback(async () => {
    const before = changes.current;
    const items = await readStarred(userId);
    if (account.current === userId && changes.current === before) setLoaded({ userId, items });
  }, [userId]);
  useEffect(() => {
    if (!isRestoring) void read();
  }, [isRestoring, read]);
  useEffect(() => onFavouritesPulled(() => void read()), [read]);

  const setStarred = useCallback(
    (item: string, on: boolean) => {
      changes.current += 1;
      setLoaded((current) => {
        const others = (current?.userId === userId ? current.items : []).filter((one) => one !== item);
        return { userId, items: on ? [item, ...others] : others };
      });
      void writeFavourite(item, on, userId).then(() => {
        if (userId) requestSync();
        return read();
      });
    },
    [userId, requestSync, read],
  );

  const value = useMemo<FavouritesValue>(() => {
    const starred = loaded?.userId === userId ? loaded.items : null;
    const known = new Set(starred);
    return { starred, isStarred: (item) => known.has(item), setStarred };
  }, [loaded, userId, setStarred]);

  return <FavouritesContext.Provider value={value}>{children}</FavouritesContext.Provider>;
}

export function useFavourites(): FavouritesValue {
  const value = useContext(FavouritesContext);
  if (!value) throw new Error('useFavourites must be used inside a FavouritesProvider');
  return value;
}
