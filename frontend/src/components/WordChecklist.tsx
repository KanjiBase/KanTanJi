import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { meaningOf } from '../lib/meaning';
import { radius, spacing, useTheme } from '../theme';
import type { VocabItem } from '../types';
import Checkbox from './Checkbox';

type Props = {
  words: VocabItem[];
  isSelected: (item: VocabItem) => boolean;
  onToggle: (item: VocabItem) => void;
  /** Two words side by side, where there is room. */
  columns?: 1 | 2;
};

/** Words to tick one by one: the word, its reading and its meaning. */
export default function WordChecklist({ words, isSelected, onToggle, columns = 1 }: Props) {
  const { palette } = useTheme();
  const { meaningLanguage } = useI18n();

  return (
    <View style={styles.list}>
      {words.map((item) => {
        const checked = isSelected(item);
        const meaning = meaningOf(item, meaningLanguage);
        return (
          <Pressable
            key={item.id}
            accessibilityRole="checkbox"
            accessibilityState={{ checked }}
            accessibilityLabel={`${item.surface}, ${meaning}`}
            onPress={() => onToggle(item)}
            style={({ hovered }: any) => [
              styles.row,
              columns === 2 && styles.half,
              { backgroundColor: hovered ? palette.surfaceAlt : 'transparent' },
            ]}
          >
            <Checkbox state={checked ? 'checked' : 'unchecked'} size={18} />
            <View style={styles.text}>
              <Text style={[styles.surface, { color: palette.text }]} numberOfLines={1}>
                {item.surface}
                {item.reading && item.reading !== item.surface ? (
                  <Text style={[styles.reading, { color: palette.textMuted }]}>
                    {'  '}
                    {item.reading}
                  </Text>
                ) : null}
              </Text>
              <Text style={[styles.meaning, { color: palette.textMuted }]} numberOfLines={2}>
                {meaning}
              </Text>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { flexDirection: 'row', flexWrap: 'wrap' },
  row: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radius.sm,
  },
  half: { width: '50%' },
  text: { flex: 1, gap: 1, minWidth: 0 },
  surface: { fontSize: 16, fontWeight: '600' },
  reading: { fontSize: 13, fontWeight: '400' },
  meaning: { fontSize: 13 },
});
