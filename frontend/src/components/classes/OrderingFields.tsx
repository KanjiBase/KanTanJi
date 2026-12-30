import React, { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { OrderingInput } from '../../api/teaching';
import { useDeckDetail } from '../../hooks/useDeckDetail';
import { useI18n } from '../../i18n';
import { between, characterAt } from '../../lib/characters';
import { titleOf } from '../../lib/languages';
import { charactersOf } from '../../offline/generators';
import { spacing, useTheme } from '../../theme';
import type { DeckMeta } from '../../types';
import SearchSelect from '../SearchSelect';
import TextField from '../TextField';

/** A range as it is typed: each end a kanji or its number, or empty. */
export type RangeDraft = { deck_id: string | null; first: string; last: string };

type Order = {
  order: string[];
  /** The kanji of the range; empty when an end is not in the order, or they are the wrong way round. */
  characters: string[];
  /** Null until the deck is read, and while the range is wrong. */
  input: OrderingInput | null;
  hasLessons: boolean;
};

/** What a typed range comes to. */
export function useOrdering(draft: RangeDraft): Order {
  const deck = useDeckDetail(draft.deck_id);
  return useMemo(() => {
    const order = deck ? charactersOf(deck) : [];
    const [first, last] = [draft.first, draft.last].map((typed) => (typed.trim() ? characterAt(typed, order) : null));
    const wrong = (draft.first.trim() && !first) || (draft.last.trim() && !last);
    const characters = wrong ? [] : between(order, first, last);
    return {
      order,
      characters,
      input: characters.length > 0 ? { deck_id: draft.deck_id, first_character: first, last_character: last } : null,
      hasLessons: Boolean(deck?.lessons?.length),
    };
  }, [deck, draft.deck_id, draft.first, draft.last]);
}

type Props = {
  decks: DeckMeta[];
  draft: RangeDraft;
  onChange: (draft: RangeDraft) => void;
  range: Order;
  disabled?: boolean;
};

/** Whose order of kanji to follow, and from which to which. */
export default function OrderingFields({ decks, draft, onChange, range, disabled }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { order, characters } = range;
  const end = (key: 'first' | 'last') => (
    <View style={styles.end}>
      <TextField
        label={t(key === 'first' ? 'ordering.first' : 'ordering.last')}
        value={draft[key]}
        onChangeText={(typed) => onChange({ ...draft, [key]: typed })}
        placeholder={key === 'first' ? `1 (${order[0]})` : `${order.length} (${order[order.length - 1]})`}
        autoCorrect={false}
        editable={!disabled}
        errorText={draft[key].trim() && !characterAt(draft[key], order) ? t('ordering.notInIt') : null}
      />
    </View>
  );
  return (
    <View style={styles.field}>
      <View style={styles.narrow}>
        <SearchSelect
          label={t('ordering.label')}
          multiple={false}
          options={decks.map((deck) => ({
            value: deck.id,
            label: titleOf(deck, meaningLanguage),
            hint: deck.is_owner ? t('home.yours') : undefined,
          }))}
          selected={draft.deck_id ? [draft.deck_id] : []}
          onChange={([deck_id]) => onChange({ deck_id: deck_id ?? null, first: '', last: '' })}
          placeholder={t('ordering.none')}
          searchPlaceholder={t('stats.deckSearch')}
          noMatches={t('stats.deckNoMatches')}
          disabled={disabled}
        />
      </View>
      {order.length > 0 ? (
        <>
          <View style={styles.row}>
            {end('first')}
            {end('last')}
          </View>
          <Text style={[styles.hint, { color: characters.length ? palette.textMuted : palette.danger }]}>
            {characters.length
              ? t('ordering.range', { first: characters[0], last: characters[characters.length - 1], count: characters.length })
              : t('ordering.empty')}
          </Text>
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  narrow: { width: '100%', maxWidth: 420 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  end: { width: 180 },
  hint: { fontSize: 14, lineHeight: 20 },
});
