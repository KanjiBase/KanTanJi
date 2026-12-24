import { useCallback, useEffect, useState } from 'react';

import { fetchPairings, type WordPairings } from '../api/words';
import { useAuth } from '../context/AuthContext';
import { useSync } from '../context/SyncContext';

const NONE: WordPairings = { can_propose: false, words: [] };

/** The learner's words KanjiBase lacked, as of now or, offline, of the last time they were read. */
export function useWordPairings(): WordPairings & { refresh: () => Promise<void> } {
  const { user } = useAuth();
  const { version } = useSync();
  const [pairings, setPairings] = useState(NONE);

  const userId = user?.id;
  const refresh = useCallback(async () => {
    // Beside the page's own work: without an answer there is nothing to show.
    setPairings(userId ? await fetchPairings().catch(() => NONE) : NONE);
  }, [userId]);

  useEffect(() => {
    void refresh();
  }, [refresh, version]);

  return { ...pairings, refresh };
}
