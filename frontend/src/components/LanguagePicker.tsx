import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { languageName } from '../lib/languages';
import { radius, spacing, useTheme } from '../theme';

type Props = {
  languages: string[];
  selected: string[];
  onChange: (languages: string[]) => void;
};

/** Which languages are allowed. At least one always is: the last cannot be unticked. */
export default function LanguagePicker({ languages, selected, onChange }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  const toggle = (code: string) => {
    const next = languages.filter((item) => (item === code ? !selected.includes(item) : selected.includes(item)));
    if (next.length > 0) onChange(next);
  };

  return (
    <View style={styles.row}>
      {languages.map((code) => {
        const active = selected.includes(code);
        return (
          <Pressable
            key={code}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: active }}
            aria-checked={active}
            onPress={() => toggle(code)}
            style={({ hovered }: any) => [
              styles.chip,
              {
                backgroundColor: active ? palette.primarySoft : palette.surface,
                borderColor: active ? palette.primary : hovered ? palette.textMuted : palette.border,
              },
            ]}
          >
            <Text style={[styles.chipText, { color: palette.text }]}>{languageName(code, t)}</Text>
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
  },
  chipText: { fontSize: 14, fontWeight: '600' },
});
