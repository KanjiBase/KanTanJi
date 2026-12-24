import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useSync } from '../../context/SyncContext';
import { usePreference } from '../../hooks/usePreference';
import { useI18n } from '../../i18n';
import { ownDecksUnder } from '../../lib/focus';
import { titleOf } from '../../lib/languages';
import { cachedDeckList } from '../../offline/cache';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta } from '../../types';
import SearchSelect from '../SearchSelect';

/** A student's own decks, listed under the class for themselves alone. */
export default function OwnDecks({ room }: { room: Classroom }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { version } = useSync();
  const [saved, save] = usePreference(`classDecks:${room.id}` as const);
  const [decks, setDecks] = useState<DeckMeta[]>([]);

  useEffect(() => {
    let cancelled = false;
    void cachedDeckList().then((list) => !cancelled && setDecks(list ?? []));
    return () => {
      cancelled = true;
    };
  }, [version]);

  const listed = ownDecksUnder(decks, room, saved ?? null);
  const all = ownDecksUnder(decks, room, { deck_ids: decks.map((deck) => deck.id) });
  const addable = all.filter((deck) => !listed.includes(deck));
  if (saved === undefined || all.length === 0) return null;

  // Decks gone since drop out with the next change.
  const keep = (next: DeckMeta[]) => save({ deck_ids: next.map((deck) => deck.id) });

  return (
    <View style={styles.section}>
      <Text style={[styles.title, { color: palette.text }]}>{t('ownDecks.title')}</Text>
      <Text style={[styles.hint, { color: palette.textMuted }]}>{t('ownDecks.hint')}</Text>
      <View style={styles.chips}>
        {listed.map((deck) => (
          <View key={deck.id} style={[styles.chip, { backgroundColor: palette.surfaceAlt }]}>
            <Text style={[styles.chipText, { color: palette.text }]}>{titleOf(deck, meaningLanguage)}</Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('ownDecks.remove', { title: titleOf(deck, meaningLanguage) })}
              hitSlop={8}
              onPress={() => keep(listed.filter((one) => one !== deck))}
            >
              <Text style={[styles.remove, { color: palette.textMuted }]}>×</Text>
            </Pressable>
          </View>
        ))}
      </View>
      {addable.length > 0 ? (
        <View style={styles.field}>
          <SearchSelect
            label={t('ownDecks.add')}
            multiple={false}
            options={addable.map((deck) => ({ value: deck.id, label: titleOf(deck, meaningLanguage) }))}
            selected={[]}
            onChange={([id]) => keep([...listed, ...addable.filter((deck) => deck.id === id)])}
            placeholder={t('ownDecks.choose')}
            searchPlaceholder={t('addWord.searchDecks')}
            noMatches={t('addWord.noDeckMatches')}
          />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
  title: { fontSize: 20, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  field: { width: '100%', maxWidth: 420 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  chipText: { fontSize: 14, fontWeight: '600' },
  remove: { fontSize: 18, fontWeight: '800' },
});
