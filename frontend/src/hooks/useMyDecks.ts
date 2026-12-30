import { useCallback, useEffect, useMemo, useState } from 'react';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import { useAuth } from '../context/AuthContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { deckProgress, type DeckProgress } from '../lib/deckProgress';
import { DEFAULT_SIZE, type Library } from '../lib/today';
import type { Schedule } from '../lib/schedule';
import { cachedDeckList } from '../offline/cache';
import type { DeckDetail, DeckMeta } from '../types';
import { useDeal } from './useDeal';

/** A deck in a list, with how far along it is: `null` until it is on the device. */
export type ListedDeck = DeckMeta & { progress: DeckProgress | null };

/** Every deck the learner has, theirs and shared, the device's copies first. */
export function useMyDecks() {
  const { user, isRestoring } = useAuth();
  const { version } = useSync();
  const { t, meaningLanguage } = useI18n();
  const read = useDeal();
  const userId = user?.id ?? null;
  const [list, setList] = useState<DeckMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [device, setDevice] = useState<(Library & { schedule: Schedule }) | null>(null);

  const reload = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const answer = await listDecks(signal);
        if (!signal?.aborted) setList(answer);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [t],
  );

  useEffect(() => {
    if (isRestoring) return;
    const controller = new AbortController();
    void cachedDeckList().then((saved) => {
      if (!controller.signal.aborted && saved) setList((current) => current ?? saved);
    });
    void reload(controller.signal);
    return () => controller.abort();
  }, [isRestoring, userId, version, reload]);

  useEffect(() => {
    if (!read) return;
    let cancelled = false;
    void read(DEFAULT_SIZE).then((next) => {
      if (!cancelled) setDevice(next);
    });
    return () => {
      cancelled = true;
    };
  }, [read, version]);

  const details = useMemo(() => new Map((device?.decks ?? []).map((deck): [string, DeckDetail] => [deck.id, deck])), [device]);
  const decks = useMemo(
    () =>
      list?.map((deck): ListedDeck => {
        const detail = details.get(deck.id);
        return { ...deck, progress: device && detail ? deckProgress(detail, device.schedule, meaningLanguage) : null };
      }) ?? null,
    [list, details, device, meaningLanguage],
  );
  return { decks, details, schedule: device?.schedule ?? null, error, reload };
}
