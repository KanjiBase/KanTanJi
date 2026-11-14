import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { meaningOf } from '../lib/meaning';
import { isKanaEntry } from '../offline/kana';
import { radius, spacing, useTheme } from '../theme';
import type { KanjiEntry, VocabItem } from '../types';
import Checkbox, { type CheckState } from './Checkbox';

type Props = {
  entry: KanjiEntry;
  expanded: boolean;
  onToggleExpanded: () => void;
  selectedCount: number;
  wholeSelected: boolean;
  isVocabSelected: (item: VocabItem) => boolean;
  onToggleKanji: () => void;
  onToggleVocab: (item: VocabItem) => void;
};

/** One kanji in the deck builder: tick the whole thing, or open it and pick words. */
export default function KanjiPicker({
  entry,
  expanded,
  onToggleExpanded,
  selectedCount,
  wholeSelected,
  isVocabSelected,
  onToggleKanji,
  onToggleVocab,
}: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();

  const state: CheckState = wholeSelected
    ? 'checked'
    : selectedCount > 0
      ? 'partial'
      : 'unchecked';

  // The kana section: the words written without kanji, shown as かな.
  const kanaGroup = isKanaEntry(entry);
  const label = kanaGroup ? 'かな' : entry.kanji;
  const readings = kanaGroup
    ? t('decks.kanaGroup')
    : [...entry.onyomi, ...entry.kunyomi].join(' · ');

  return (
    <View
      style={[
        styles.card,
        {
          backgroundColor: palette.surface,
          borderColor: selectedCount > 0 ? palette.primary : palette.border,
        },
      ]}
    >
      <View style={styles.headerRow}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: wholeSelected }}
          accessibilityLabel={`Select all ${entry.vocab.length} words for ${label}`}
          onPress={onToggleKanji}
          style={styles.checkboxHit}
        >
          <Checkbox state={state} />
        </Pressable>

        <Pressable
          accessibilityRole="button"
          onPress={onToggleExpanded}
          style={({ hovered }: any) => [
            styles.headerBody,
            { backgroundColor: hovered ? palette.surfaceAlt : 'transparent' },
          ]}
        >
          <Text style={[styles.kanji, kanaGroup && styles.kanaLabel, { color: palette.text }]}>
            {label}
          </Text>
          <View style={styles.headerText}>
            <Text style={[styles.readings, { color: palette.textMuted }]} numberOfLines={1}>
              {readings || '—'}
            </Text>
            <Text style={[styles.count, { color: palette.textMuted }]}>
              {selectedCount > 0
                ? t('decks.wordCount', { count: selectedCount, total: entry.vocab.length })
                : t('decks.wordTotal', { count: entry.vocab.length })}
            </Text>
          </View>
          <Text style={[styles.chevron, { color: palette.textMuted }]}>
            {expanded ? '▲' : '▼'}
          </Text>
        </Pressable>
      </View>

      {expanded ? (
        <View style={[styles.vocabList, { borderTopColor: palette.border }]}>
          {entry.vocab.map((item) => {
            const checked = isVocabSelected(item);
            return (
              <Pressable
                key={item.id}
                accessibilityRole="checkbox"
                accessibilityState={{ checked }}
                accessibilityLabel={`${item.surface}, ${meaningOf(item, meaningLanguage)}`}
                onPress={() => onToggleVocab(item)}
                style={({ hovered }: any) => [
                  styles.vocabRow,
                  { backgroundColor: hovered ? palette.surfaceAlt : 'transparent' },
                ]}
              >
                <Checkbox state={checked ? 'checked' : 'unchecked'} size={18} />
                <View style={styles.vocabText}>
                  <Text style={[styles.surface, { color: palette.text }]}>
                    {item.surface}
                    <Text style={[styles.reading, { color: palette.textMuted }]}>
                      {'  '}
                      {item.reading}
                    </Text>
                  </Text>
                  <Text style={[styles.imi, { color: palette.textMuted }]}>
                    {meaningOf(item, meaningLanguage)}
                  </Text>
                </View>
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 1,
    borderRadius: radius.md,
    overflow: 'hidden',
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  checkboxHit: {
    paddingVertical: spacing.lg,
    paddingLeft: spacing.lg,
    paddingRight: spacing.md,
  },
  headerBody: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.md,
    paddingRight: spacing.lg,
  },
  kanji: {
    fontSize: 30,
    fontWeight: '700',
    minWidth: 40,
    textAlign: 'center',
  },
  // Two kana, not one kanji: smaller, so the tile keeps its width.
  kanaLabel: {
    fontSize: 20,
  },
  headerText: {
    flex: 1,
    gap: 2,
  },
  readings: {
    fontSize: 14,
  },
  count: {
    fontSize: 12,
  },
  chevron: {
    fontSize: 11,
  },
  vocabList: {
    borderTopWidth: 1,
  },
  vocabRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  vocabText: {
    flex: 1,
    gap: 2,
  },
  surface: {
    fontSize: 16,
    fontWeight: '600',
  },
  reading: {
    fontSize: 14,
    fontWeight: '400',
  },
  imi: {
    fontSize: 13,
  },
});
