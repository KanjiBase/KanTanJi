import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { tagName, type TagCount } from '../lib/tags';
import { radius, spacing, useTheme } from '../theme';

type Props = {
  tags: TagCount[];
  /** The chosen tags. Empty means any word. */
  selected: string[];
  onChange: (tags: string[]) => void;
};

/**
 * Which word tags to practise: chips like the lesson picker's, each with how
 * many words carry it. A word needs one of the chosen tags; choosing none
 * ("Any word") is no filter at all.
 */
export default function TagPicker({ tags, selected, onChange }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  const toggle = (tag: string) =>
    onChange(selected.includes(tag) ? selected.filter((item) => item !== tag) : [...selected, tag]);

  const chip = (active: boolean, hovered: boolean) => ({
    backgroundColor: active ? palette.primarySoft : palette.surface,
    borderColor: active ? palette.primary : hovered ? palette.textMuted : palette.border,
  });

  return (
    <View style={styles.row}>
      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: selected.length === 0 }}
        onPress={() => onChange([])}
        style={({ hovered }: any) => [styles.chip, chip(selected.length === 0, hovered)]}
      >
        <Text style={[styles.chipText, { color: palette.text }]}>{t('tags.anyWord')}</Text>
      </Pressable>
      {tags.map(({ tag, count }) => {
        const active = selected.includes(tag);
        return (
          <Pressable
            key={tag}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: active }}
            accessibilityLabel={`${tagName(tag, t)}, ${t('tags.wordCount', { count })}`}
            onPress={() => toggle(tag)}
            style={({ hovered }: any) => [styles.chip, chip(active, hovered)]}
          >
            <Text style={[styles.chipText, { color: palette.text }]}>
              {tagName(tag, t)}
              <Text style={{ color: palette.textMuted, fontWeight: '500' }}> · {count}</Text>
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs + 2,
    paddingHorizontal: spacing.md,
    maxWidth: '100%',
  },
  chipText: { fontSize: 14, fontWeight: '600' },
});
