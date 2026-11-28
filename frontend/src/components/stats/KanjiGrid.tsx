import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n, type TranslationKey } from '../../i18n';
import { radius, spacing, useTheme } from '../../theme';
import type { KanjiStat, KanjiStatus } from '../../types';
import { STATUS_ORDER, percent } from './format';

type Props = {
  kanji: KanjiStat[];
  selected: string | null;
  onSelect: (kanji: string | null) => void;
  /** A class: show how many students struggle with each. */
  forClass?: boolean;
  /** Groups folded away: only their heading (with the count) is shown. */
  collapsed: ReadonlySet<KanjiStatus>;
  onToggle: (status: KanjiStatus) => void;
};

const HEADINGS: Record<KanjiStatus, TranslationKey> = {
  weak: 'stats.statusWeak',
  learning: 'stats.statusLearning',
  strong: 'stats.statusStrong',
  few: 'stats.statusFew',
};

/**
 * Every kanji practised, as tiles grouped by how they are going: weak first,
 * then still learning, strong, and those with too few answers to judge.
 *
 * The group carries the verdict and each tile its accuracy as a number; the
 * colour only repeats them. (The theme's red and amber are too close to tell
 * apart for many readers — and in print — so nothing rests on hue.)
 *
 * Each group folds away behind its heading, which keeps its count, so a long
 * list (all the strong ones, or the many with too few answers) can be put
 * aside to reach the rest.
 */
export default function KanjiGrid({ kanji, selected, onSelect, forClass = false, collapsed, onToggle }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();

  const tone: Record<KanjiStatus, [string, string]> = {
    weak: [palette.dangerSoft, palette.danger],
    learning: [palette.warningSoft, palette.warning],
    strong: [palette.successSoft, palette.success],
    few: [palette.surfaceAlt, palette.border],
  };

  return (
    <View style={styles.wrapper}>
      {STATUS_ORDER.map((status) => {
        const items = kanji.filter((item) => item.status === status);
        if (!items.length) return null;
        // Within a group, the worst first; the few-answers group by how much was asked.
        const sorted =
          status === 'few'
            ? [...items].sort((a, b) => b.answers - a.answers)
            : [...items].sort((a, b) => a.accuracy - b.accuracy || b.answers - a.answers);
        const [background, accent] = tone[status];
        const open = !collapsed.has(status);
        return (
          <View key={status} style={styles.group}>
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ expanded: open }}
              aria-expanded={open}
              onPress={() => onToggle(status)}
              style={({ hovered }: any) => [
                styles.headingButton,
                { backgroundColor: hovered ? palette.surfaceAlt : 'transparent' },
              ]}
            >
              <Text style={[styles.chevron, { color: palette.textMuted }]}>{open ? '▾' : '▸'}</Text>
              <Text style={[styles.heading, { color: palette.text }]}>
                {t(HEADINGS[status])} · {items.length}
              </Text>
            </Pressable>
            {open ? (
              <View style={styles.tiles}>
                {sorted.map((item) => {
                  const active = item.kanji === selected;
                  return (
                    <Pressable
                      key={item.kanji}
                      accessibilityRole="button"
                      accessibilityState={{ selected: active }}
                      accessibilityLabel={`${item.kanji}: ${t(HEADINGS[status])}, ${percent(item.accuracy, language)}, ${t('stats.answersCount', { count: item.answers })}`}
                      onPress={() => onSelect(active ? null : item.kanji)}
                      style={({ hovered }: any) => [
                        styles.tile,
                        {
                          backgroundColor: background,
                          borderColor: active ? palette.primary : hovered ? palette.textMuted : 'transparent',
                        },
                      ]}
                    >
                      <View style={[styles.accent, { backgroundColor: accent }]} />
                      <Text style={[styles.char, { color: palette.text }]}>{item.kanji}</Text>
                      <Text style={[styles.value, { color: palette.text }]}>{percent(item.accuracy, language)}</Text>
                      <Text style={[styles.count, { color: palette.textMuted }]}>
                        {forClass && item.struggling > 0
                          ? t('stats.strugglingShort', { count: item.struggling, total: item.students })
                          : `${item.answers}×`}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            ) : null}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.lg },
  group: { gap: spacing.sm },
  // Its own width only, so the hover tint hugs the text; the negative margin
  // keeps the text in line with the tiles below.
  headingButton: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingVertical: 4,
    paddingHorizontal: spacing.sm,
    marginHorizontal: -spacing.sm,
    borderRadius: radius.sm,
  },
  chevron: { fontSize: 13, width: 12 },
  heading: { fontSize: 14, fontWeight: '700' },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  tile: {
    width: 72,
    alignItems: 'center',
    paddingTop: spacing.sm,
    paddingBottom: spacing.xs,
    borderRadius: radius.md,
    borderWidth: 2,
    overflow: 'hidden',
  },
  accent: { position: 'absolute', top: 0, left: 0, right: 0, height: 4 },
  char: { fontSize: 28, fontWeight: '600', lineHeight: 36 },
  value: { fontSize: 13, fontWeight: '700', fontVariant: ['tabular-nums'] },
  count: { fontSize: 11 },
});
