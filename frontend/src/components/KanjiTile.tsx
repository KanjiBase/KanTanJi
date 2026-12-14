import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { shortTagName, sortTags } from '../lib/tags';
import { radius, spacing, useTheme } from '../theme';
import type { KanjiEntry } from '../types';
import Checkbox, { type CheckState } from './Checkbox';
import LessonMenu from './LessonMenu';

type Props = {
  entry: KanjiEntry;
  /** How many of its words are picked. */
  picked: number;
  /** Tick or untick all of its words. */
  onToggle: () => void;
  /** Open its words, to pick them one by one. */
  onOpenWords: () => void;
  /** The lesson of the deck being built it is in, once that deck has lessons. */
  lesson?: Omit<React.ComponentProps<typeof LessonMenu>, 'label' | 'variant'>;
};

/** The tile's size: small enough for six to eight across a desktop column. */
export const TILE_WIDTH = 104;

/**
 * One kanji in the deck builder's grid. Tapping the tile takes all of its
 * words (or drops them); "Words" opens them to pick one by one. Once the deck
 * has lessons, a menu above "Words" puts the kanji in one.
 */
export default function KanjiTile({ entry, picked, onToggle, onOpenWords, lesson }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const total = entry.vocab.length;
  const state: CheckState = picked === 0 ? 'unchecked' : picked === total ? 'checked' : 'partial';
  const readings = [...entry.onyomi, ...entry.kunyomi].join(' · ');
  // KanjiBase's tags on the kanji (its JLPT and WaniKani level…), in short.
  const tags = sortTags((entry.tags ?? []).map((tag) => ({ tag })))
    .map(({ tag }) => shortTagName(tag, t))
    .join(' · ');

  return (
    <View
      style={[
        styles.tile,
        {
          backgroundColor: state === 'unchecked' ? palette.surface : palette.primarySoft,
          borderColor: state === 'unchecked' ? palette.border : palette.primary,
        },
      ]}
    >
      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: state === 'checked' ? true : state === 'partial' ? 'mixed' : false }}
        accessibilityLabel={t('decks.tileLabel', { kanji: entry.kanji, count: total })}
        accessibilityHint={readings || undefined}
        onPress={onToggle}
        style={({ hovered }: any) => [styles.face, hovered && { backgroundColor: palette.surfaceAlt }]}
      >
        <View style={styles.check}>
          <Checkbox state={state} size={16} />
        </View>
        <Text style={[styles.kanji, { color: palette.text }]}>{entry.kanji}</Text>
        <Text style={[styles.count, { color: palette.textMuted }]}>
          {picked > 0 ? `${picked}/${total}` : t('decks.wordTotal', { count: total })}
        </Text>
        {tags ? (
          <Text style={[styles.tags, { color: palette.primary }]} numberOfLines={1}>
            {tags}
          </Text>
        ) : null}
      </Pressable>
      {lesson ? (
        <LessonMenu {...lesson} label={t('lessons.lessonOf', { what: entry.kanji })} variant="row" />
      ) : null}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={t('decks.openWordsOf', { kanji: entry.kanji })}
        onPress={onOpenWords}
        disabled={total === 0}
        style={({ hovered }: any) => [
          styles.words,
          { borderTopColor: palette.border },
          hovered && { backgroundColor: palette.surfaceAlt },
        ]}
      >
        <Text style={[styles.wordsText, { color: total === 0 ? palette.textMuted : palette.primary }]}>
          {t('decks.words')}
        </Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    width: TILE_WIDTH,
    borderWidth: 1.5,
    borderRadius: radius.md,
    overflow: 'hidden',
  },
  // Grows to fill a tile stretched to the tallest in its row (one with
  // tags), so the space goes here rather than under "Words".
  face: {
    flexGrow: 1,
    alignItems: 'center',
    paddingTop: spacing.md,
    paddingBottom: spacing.sm,
    gap: 2,
  },
  check: { position: 'absolute', top: 6, left: 6 },
  kanji: { fontSize: 36, fontWeight: '700', lineHeight: 44 },
  count: { fontSize: 12 },
  tags: { fontSize: 11, fontWeight: '700', paddingHorizontal: spacing.xs },
  words: {
    borderTopWidth: 1,
    paddingVertical: 6,
    alignItems: 'center',
  },
  wordsText: { fontSize: 12, fontWeight: '700' },
});
