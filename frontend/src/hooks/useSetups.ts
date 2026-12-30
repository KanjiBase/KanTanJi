import { useState } from 'react';

import { MAX_SETUPS } from '../lib/practicePlan';
import type { PracticeSetup, SavedSetup } from '../lib/preferences';
import { newId } from '../offline/outbox';
import { usePreference } from './usePreference';

/** The practices saved under a name, the same on every device of the account. */
export function useSetups() {
  const [saved, save] = usePreference('setups', { live: true });
  const [justKept, setJustKept] = useState<string | null>(null);
  const setups = saved?.setups ?? [];
  return {
    /** `null` until they have been read. */
    setups: saved === undefined ? null : setups,
    full: setups.length >= MAX_SETUPS,
    justKept,
    /** Adds one, or changes the one with this id. */
    keep: ({ id, name, setup }: { id?: string; name: string; setup: PracticeSetup }) => {
      const kept: SavedSetup = { id: id ?? newId(), name, setup };
      save({ setups: id ? setups.map((one) => (one.id === id ? kept : one)) : [...setups, kept] });
      setJustKept(name);
    },
    remove: (id: string) => save({ setups: setups.filter((one) => one.id !== id) }),
    /** One place earlier. */
    raise: (id: string) => {
      const at = setups.findIndex((one) => one.id === id);
      if (at <= 0) return;
      const next = [...setups];
      [next[at - 1], next[at]] = [next[at], next[at - 1]];
      save({ setups: next });
    },
  };
}
