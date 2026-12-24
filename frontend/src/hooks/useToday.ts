import { useEffect, useState } from 'react';

import { useSync } from '../context/SyncContext';
import { DEFAULT_SIZE, doneToday, drawSet, newSet, todaySet, trickySet, type SetSize } from '../lib/today';
import { useDeal } from './useDeal';
import { usePreference } from './usePreference';

/** Which sets of cards there are. Whether, never how many: PRINCIPLES.md, 9. */
export type Today = { done: boolean; hasDecks: boolean; hasToday: boolean; hasNew: boolean; hasTricky: boolean; hasDraw: boolean };

export function useToday(): { today: Today | null; size: SetSize; setSize: (size: SetSize) => void } {
  const read = useDeal();
  const { version } = useSync();
  const [saved, save] = usePreference('today');
  const [today, setToday] = useState<Today | null>(null);

  useEffect(() => {
    if (!read) return;
    let cancelled = false;
    void read(DEFAULT_SIZE).then((deal) => {
      if (cancelled) return;
      setToday({
        done: doneToday(deal.schedule, deal.now),
        hasDecks: deal.sources.length > 0,
        hasToday: todaySet(deal).length > 0,
        hasNew: newSet(deal).length > 0,
        hasTricky: trickySet(deal).length > 0,
        hasDraw: drawSet(deal).length > 0,
      });
    });
    return () => {
      cancelled = true;
    };
  }, [read, version]);

  return { today, size: saved?.size ?? DEFAULT_SIZE, setSize: (size) => save({ size }) };
}
