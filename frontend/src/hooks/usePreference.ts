import { useCallback, useEffect, useState } from 'react';

import { useAuth } from '../context/AuthContext';
import { useSync } from '../context/SyncContext';
import type { PreferenceKey, PreferenceValue } from '../lib/preferences';
import { onPreferencesChanged, readPreference, writePreference } from '../offline/preferences';

/**
 * One remembered choice: `undefined` until it has been read, `null` when none
 * was ever made. Without a key (not known yet) it stays unread. Read once per
 * key: a choice arriving from another device must not change an open page,
 * unless it is `live`, for what the page is about rather than set to.
 */
export function usePreference<K extends PreferenceKey>(
  key: K | null,
  { live = false }: { live?: boolean } = {},
): [PreferenceValue<K> | null | undefined, (value: PreferenceValue<K>) => void] {
  const { user, isRestoring } = useAuth();
  const { requestSync } = useSync();
  const userId = user?.id ?? null;
  const owner = `${userId}/${key}`;
  const [state, setState] = useState<{ owner: string; value: PreferenceValue<K> | null } | null>(null);

  useEffect(() => {
    if (key === null || isRestoring) return;
    let cancelled = false;
    const read = () =>
      void readPreference(key, userId).then((value) => {
        if (!cancelled) setState({ owner, value });
      });
    read();
    const stopListening = live ? onPreferencesChanged(read) : undefined;
    return () => {
      cancelled = true;
      stopListening?.();
    };
  }, [key, userId, isRestoring, owner, live]);

  const set = useCallback(
    (value: PreferenceValue<K>) => {
      if (key === null) return;
      setState({ owner, value });
      void writePreference(key, value, userId).then(() => {
        if (userId) requestSync();
      });
    },
    [key, userId, owner, requestSync],
  );

  return [state?.owner === owner ? state.value : undefined, set];
}
