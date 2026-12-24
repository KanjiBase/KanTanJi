import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n, type TranslationKey } from '../i18n';
import { LEVELS, type Level } from '../lib/memory';
import { radius, spacing, useTheme } from '../theme';

export const LEVEL_KEYS: Record<Level, TranslationKey> = {
  0: 'memory.level0',
  1: 'memory.level1',
  2: 'memory.level2',
  3: 'memory.level3',
  4: 'memory.level4',
};

const HEIGHT = 96;

type Props = {
  /** How many items are at each level (`lib/memory.ts`). */
  counts: number[];
  /** Makes the bars buttons, one of which may be chosen. */
  selected?: Level | null;
  onSelect?: (level: Level) => void;
};

/** What is known and how firmly: a bar per level, each with its count and name. */
export default function MemoryBars({ counts, selected = null, onSelect }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const top = Math.max(1, ...counts);

  return (
    <View style={styles.row} testID="memory" accessibilityRole="list" accessibilityLabel={t('memory.title')}>
      {LEVELS.map((level) => {
        const count = counts[level];
        const bar = (
          <>
            <View style={styles.plot}>
              <Text style={[styles.count, { color: palette.text }]}>{count}</Text>
              <View
                style={[
                  styles.bar,
                  {
                    height: count === 0 ? 2 : Math.max(6, (count / top) * HEIGHT),
                    backgroundColor: count === 0 ? palette.border : palette.primary,
                    opacity: selected === null || selected === level ? 1 : 0.4,
                  },
                ]}
              />
            </View>
            <Text style={[styles.name, { color: selected === level ? palette.text : palette.textMuted }]}>{t(LEVEL_KEYS[level])}</Text>
          </>
        );
        const label = `${t(LEVEL_KEYS[level])}: ${count}`;
        return onSelect ? (
          <Pressable
            key={level}
            accessibilityRole="button"
            accessibilityLabel={label}
            aria-pressed={selected === level}
            onPress={() => onSelect(level)}
            style={({ hovered }: any) => [styles.column, hovered && { backgroundColor: palette.surfaceAlt }]}
          >
            {bar}
          </Pressable>
        ) : (
          <View key={level} style={styles.column} accessible accessibilityLabel={label}>
            {bar}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', gap: spacing.xs, maxWidth: 520 },
  column: { flex: 1, minWidth: 0, gap: spacing.xs, alignItems: 'center', borderRadius: radius.sm, paddingVertical: spacing.xs },
  plot: { height: HEIGHT + 22, justifyContent: 'flex-end', alignItems: 'center', alignSelf: 'stretch', gap: 2 },
  count: { fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
  bar: { width: '55%', maxWidth: 40, borderTopLeftRadius: 4, borderTopRightRadius: 4 },
  name: { fontSize: 12, lineHeight: 16, textAlign: 'center' },
});
