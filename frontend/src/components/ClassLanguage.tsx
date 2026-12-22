import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useMeaningLanguages } from '../hooks/useMeaningLanguages';
import { useI18n } from '../i18n';
import { languageName } from '../lib/languages';
import { spacing, useTheme } from '../theme';
import OptionRow from './OptionRow';

type Props = {
  /** `null`: none chosen, so homework follows its course. */
  selected: string | null;
  onSelect: (language: string) => void;
};

/** The language a class's new homework is in. */
export default function ClassLanguage({ selected, onSelect }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const languages = useMeaningLanguages();
  // The chosen one stays visible even when no course has it (any more).
  const choices = [...new Set([...languages, ...(selected ? [selected] : [])])];

  return (
    <View style={styles.field}>
      <Text style={[styles.label, { color: palette.textMuted }]}>{t('classes.language')}</Text>
      <OptionRow<string>
        size="sm"
        selected={selected ?? ''}
        onSelect={onSelect}
        choices={choices.map((code) => ({ value: code, label: languageName(code, t) }))}
      />
      <Text style={[styles.hint, { color: palette.textMuted }]}>{t('classes.languageHint')}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  hint: { fontSize: 13, lineHeight: 19 },
});
