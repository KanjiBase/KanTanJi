import { useEffect, useState } from 'react';

import { ApiError } from '../api/client';
import { lookUpWord } from '../api/words';
import { useNetwork } from '../context/NetworkContext';
import { findInDecks, type FoundWord } from '../lib/words';
import { offlineDecks } from '../offline/cache';

/** Typing pauses this long before KanjiBase is asked. */
const PAUSE = 400;

export type WordLookupState = {
  /** `offline`: only the downloaded courses were searched. `unreachable`: KanjiBase did not answer. */
  status: 'idle' | 'loading' | 'done' | 'offline' | 'unreachable';
  words: FoundWord[];
  readings: { reading: string }[];
};

const IDLE: WordLookupState = { status: 'idle', words: [], readings: [] };

/** What KanjiBase has for the word as it is typed; from the downloaded courses where it cannot be asked. */
export function useWordLookup(query: string): WordLookupState {
  const { isOnline } = useNetwork();
  const [state, setState] = useState<{ query: string; result: WordLookupState }>({ query: '', result: IDLE });

  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    const finish = (result: WordLookupState) => {
      if (!controller.signal.aborted) setState({ query, result });
    };
    const fromDecks = async (status: 'offline' | 'unreachable') =>
      finish({ status, words: findInDecks(query, await offlineDecks()), readings: [] });

    const timer = setTimeout(() => {
      if (!isOnline) {
        void fromDecks('offline');
        return;
      }
      lookUpWord(query, controller.signal).then(
        (found) => finish({ status: 'done', ...found }),
        (error) => {
          if (controller.signal.aborted) return;
          void fromDecks(error instanceof ApiError && error.isNetworkError ? 'offline' : 'unreachable');
        },
      );
    }, PAUSE);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, isOnline]);

  if (!query) return IDLE;
  // An answer about the word before this one is no answer.
  return state.query === query ? state.result : { ...IDLE, status: 'loading' };
}
