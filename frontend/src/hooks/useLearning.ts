import { useCallback, useMemo } from 'react';

import { useFocus } from '../context/FocusContext';
import { withActive, type Learning } from '../lib/deckUnits';
import type { ActiveDecksChoice, OrderChoice, UnitRef } from '../lib/preferences';
import type { DeckDetail } from '../types';
import { usePreference } from './usePreference';

/**
 * What the learner decided about learning: the order, where they start in it,
 * and the decks new words come from. `null` until it has been read.
 */
export function useLearning() {
  const { focused } = useFocus();
  const [order, saveOrder] = usePreference('order', { live: true });
  const [active, saveActive] = usePreference('activeDecks', { live: true });
  const learning = useMemo<Learning | null>(
    () => (order === undefined || active === undefined ? null : { order, active }),
    [order, active],
  );

  const decide = useCallback(
    (chosen: OrderChoice, decks: ActiveDecksChoice) => {
      saveOrder(chosen);
      saveActive(decks);
    },
    [saveOrder, saveActive],
  );
  const setActive = (decks: DeckDetail[], refs: UnitRef[], on: boolean) => {
    if (learning) saveActive(withActive(decks, learning, refs, on));
  };
  return {
    learning,
    decide,
    setActive,
    /** Nobody has asked yet, and there is no class to say. */
    undecided: learning !== null && learning.order === null && focused === null,
  };
}
