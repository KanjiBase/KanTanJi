import { useEffect, useMemo, useState } from 'react';

import { useFavourites } from '../context/FavouritesContext';
import { useSync } from '../context/SyncContext';
import { exercisesFor } from '../exercises/registry';
import { itemLevels, levelCounts } from '../lib/memory';
import type { BundleChoice, BundleName, BundlesChoice } from '../lib/preferences';
import { pickSet } from '../lib/practiceSet';
import { DEFAULT_SIZE, drawSet, newSet, refsIn, reviewDone, SMALL_SIZE, trickySet, type Deal, type Library } from '../lib/today';
import { useDeal } from './useDeal';
import { useLearning } from './useLearning';
import { usePreference } from './usePreference';

/** Which sets there are. Whether, never how many: PRINCIPLES.md, 9. */
export type Today = {
  done: boolean;
  hasDecks: boolean;
  hasToday: boolean;
  hasNew: boolean;
  /** Whether anything keeps slipping, and whether the exercise chosen for it can ask it. */
  hasTricky: boolean;
  canTricky: boolean;
  canFavourites: boolean;
  hasDraw: boolean;
  /** How many items are known how firmly (`lib/memory.ts`). */
  levels: number[];
};

export function useToday() {
  const read = useDeal();
  const learning = useLearning();
  // Another decision about what to learn deals other cards.
  const decided = JSON.stringify(learning.learning);
  const { version } = useSync();
  const { starred } = useFavourites();
  const [saved, save] = usePreference('today');
  const [bundles, saveBundles] = usePreference('bundles');
  const [deal, setDeal] = useState<(Deal & Library) | null>(null);

  useEffect(() => {
    if (!read) return;
    let cancelled = false;
    void read(DEFAULT_SIZE).then((next) => {
      if (!cancelled) setDeal(next);
    });
    return () => {
      cancelled = true;
    };
  }, [read, version, decided]);

  const { review, tricky, favourites } = bundles ?? {};
  const today = useMemo<Today | null>(() => {
    if (!deal || bundles === undefined) return null;
    const reviewed = exercisesFor(review?.mode);
    const canTricky = pickSet('tricky', exercisesFor(tricky?.mode), deal).length > 0;
    return {
      done: reviewDone(reviewed, deal.schedule, deal.now),
      hasDecks: deal.sources.length > 0,
      hasToday: pickSet('today', reviewed, deal).length > 0,
      hasNew: newSet(deal).length > 0,
      canTricky,
      hasTricky: canTricky || trickySet(deal).length > 0,
      canFavourites: pickSet('items', exercisesFor(favourites?.mode), deal, starred ?? []).length > 0,
      hasDraw: drawSet(deal).length > 0,
      levels: levelCounts(itemLevels(deal.schedule, refsIn(deal))),
    };
  }, [deal, bundles, review, tricky, favourites, starred]);

  return {
    today,
    learning,
    library: deal,
    starred: starred ?? [],
    size: saved?.size ?? DEFAULT_SIZE,
    setSize: (size: number) => save({ size }),
    /** How many a set has: as the learner chose, else as it usually does. */
    sizeOf: (name: BundleName): number => bundles?.[name]?.size ?? (name === 'favourites' ? DEFAULT_SIZE : SMALL_SIZE),
    choiceOf: (name: BundleName): BundleChoice => bundles?.[name] ?? {},
    setChoice: (name: BundleName, choice: BundleChoice) => saveBundles({ ...bundles, [name]: choice } as BundlesChoice),
  };
}
