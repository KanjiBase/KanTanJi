import { withActive } from '../lib/deckUnits';
import { decksReplaced, type UnitRef } from '../lib/preferences';
import type { DeckDetail } from '../types';
import { useLearning } from './useLearning';
import { usePreference } from './usePreference';

type Became = {
  gone: string[];
  into: UnitRef[];
  /** Decks to learn from now on; without them, what was learned goes on as what it became. */
  learn?: UnitRef[];
};

/** After decks became others: what named them, in what is being learned and in saved practices, names those. */
export function useDecksMerged(): (decks: DeckDetail[], became: Became) => void {
  const { learning } = useLearning();
  const [active, saveActive] = usePreference('activeDecks', { live: true });
  const [saved, saveSetups] = usePreference('setups', { live: true });
  return (decks, { gone, into, learn }) => {
    if (learn?.length && learning) {
      saveActive({ decks: withActive(decks, learning, learn, true).decks.filter((ref) => !gone.includes(ref.deck_id)) });
    } else if (active) {
      saveActive({ decks: decksReplaced(active.decks, gone, learn ?? into) });
    }
    if (saved) {
      saveSetups({
        setups: saved.setups.map((one) =>
          typeof one.setup.decks === 'string' ? one : { ...one, setup: { ...one.setup, decks: decksReplaced(one.setup.decks, gone, into) } },
        ),
      });
    }
  };
}
