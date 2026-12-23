import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import * as teaching from '../../api/teaching';
import { useI18n } from '../../i18n';
import { titleOf } from '../../lib/languages';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta } from '../../types';
import ConfirmDialog from '../ConfirmDialog';
import SearchSelect from '../SearchSelect';

type Props = {
  room: Classroom;
  decks: DeckMeta[];
  /** Decks in the curriculum: it shares them, so they are not listed again. */
  studied: ReadonlySet<string>;
  editable: boolean;
  busy: boolean;
  /** Make a change, then read the class again. */
  run: (action: () => Promise<unknown>) => void;
};

/** A teacher's own decks shared with the class besides its curriculum. */
export default function SharedDecks({ room, decks, studied, editable, busy, run }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [unsharing, setUnsharing] = useState<{ id: string; title: string } | null>(null);

  const nameOf = (id: string): string => {
    const named = decks.find((deck) => deck.id === id);
    return named ? titleOf(named, meaningLanguage) : t('classes.unknownDeck');
  };
  const onlyShared = room.deck_ids.filter((id) => !studied.has(id));
  const shareable = decks.filter((deck) => deck.is_owner && deck.is_custom && !room.deck_ids.includes(deck.id));
  if (onlyShared.length === 0 && !(editable && shareable.length > 0)) return null;

  return (
    <View style={styles.section}>
      <Text style={[styles.title, { color: palette.text }]}>{t('classes.sharedDecks')}</Text>
      <Text style={[styles.hint, { color: palette.textMuted }]}>{t('classes.sharedDecksHint')}</Text>
      <View style={styles.chips}>
        {onlyShared.map((id) => (
          <View key={id} style={[styles.chip, { backgroundColor: palette.surfaceAlt }]}>
            <Text style={[styles.chipText, { color: palette.text }]}>{nameOf(id)}</Text>
            {editable ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${t('decks.stopSharing')}: ${nameOf(id)}`}
                hitSlop={8}
                onPress={() => setUnsharing({ id, title: nameOf(id) })}
              >
                <Text style={[styles.remove, { color: palette.danger }]}>×</Text>
              </Pressable>
            ) : null}
          </View>
        ))}
      </View>
      {editable && shareable.length > 0 ? (
        <View style={styles.field}>
          <SearchSelect
            label={t('classes.shareDeck')}
            multiple={false}
            options={shareable.map((deck) => ({ value: deck.id, label: titleOf(deck, meaningLanguage) }))}
            selected={[]}
            onChange={(values) =>
              values[0] ? run(() => teaching.shareDeck(room.id, values[0])) : undefined
            }
            placeholder={t('classes.addStudyPlaceholder')}
            searchPlaceholder={t('stats.deckSearch')}
            noMatches={t('stats.deckNoMatches')}
            disabled={busy}
          />
        </View>
      ) : null}
      <ConfirmDialog
        visible={unsharing !== null}
        title={t('decks.stopSharing')}
        message={t('classes.stopSharingConfirm', { title: unsharing?.title ?? '' })}
        confirmLabel={t('decks.stopSharing')}
        destructive
        onCancel={() => setUnsharing(null)}
        onConfirm={() => {
          const deck = unsharing;
          setUnsharing(null);
          if (deck) run(() => teaching.unshareDeck(room.id, deck.id));
        }}
      />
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
