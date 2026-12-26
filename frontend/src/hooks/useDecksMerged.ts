import { decksReplaced } from '../lib/preferences';
import { usePreference } from './usePreference';

/** After decks became one: what named the others names that one, in what is being learned and in saved practices. */
export function useDecksMerged(): (into: string, deckIds: string[]) => void {
  const [active, saveActive] = usePreference('activeDecks', { live: true });
  const [saved, saveSetups] = usePreference('setups', { live: true });
  return (into, deckIds) => {
    // The one that took them in has other parts now, so what named a part names all of it.
    const replaced = (refs: Parameters<typeof decksReplaced>[0]) => decksReplaced(refs, deckIds, into);
    if (active) saveActive({ decks: replaced(active.decks) });
    if (saved) {
      saveSetups({
        setups: saved.setups.map((one) =>
          typeof one.setup.decks === 'string' ? one : { ...one, setup: { ...one.setup, decks: replaced(one.setup.decks) } },
        ),
      });
    }
  };
}
