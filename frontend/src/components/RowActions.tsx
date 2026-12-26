import React from 'react';

import { useFavourites } from '../context/FavouritesContext';
import { useStartSet } from '../hooks/useStartSet';
import { useI18n } from '../i18n';
import type { EntryRow } from '../lib/deckRows';
import { MAX_SET } from '../lib/practicePlan';
import Button from './Button';

/** What can be done with the words or kanji of any deck: a star for them, or a practice of them. */
export default function RowActions({ rows, onDone }: { rows: EntryRow[]; onDone: () => void }) {
  const { t } = useI18n();
  const { isStarred, setStarred } = useFavourites();
  const startSet = useStartSet();
  const refs = rows.flatMap((row) => row.ref ?? []);
  if (refs.length === 0) return null;
  const starred = refs.every(isStarred);
  return (
    <>
      <Button size="sm" label={t('myDecks.practise')} onPress={() => startSet({ set: 'items', items: refs, size: Math.min(refs.length, MAX_SET) })} />
      <Button
        size="sm"
        variant="secondary"
        label={t(starred ? 'rows.unstar' : 'rows.star')}
        onPress={() => {
          refs.filter((ref) => isStarred(ref) === starred).forEach((ref) => setStarred(ref, !starred));
          onDone();
        }}
      />
    </>
  );
}
