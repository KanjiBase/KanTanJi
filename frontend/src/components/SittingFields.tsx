import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n, type TranslationKey } from '../i18n';
import { spacing, useTheme } from '../theme';
import type { ResultsShown } from '../types';
import Banner from './Banner';
import OptionRow from './OptionRow';
import TextField from './TextField';

type Rules = { max_attempts?: number | null; results_shown?: ResultsShown };

type Props = {
  value: Rules;
  onChange: (rules: Rules) => void;
  /** What of it cannot work, if anything. */
  problem: TranslationKey | null;
  disabled: boolean;
};

const HINTS: Record<ResultsShown, TranslationKey> = {
  on_close: 'tests.resultsOnCloseHint',
  after_last_attempt: 'tests.resultsAfterLastHint',
  after_submit: 'tests.resultsAfterSubmitHint',
};

/** How often a paper may be handed in and when its answers are shown: a test's, or of questions in homework. */
export default function SittingFields({ value, onChange, problem, disabled }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const shown = value.results_shown ?? 'after_submit';
  return (
    <View style={styles.form}>
      <View style={styles.short}>
        <TextField
          label={t('tests.maxAttempts', { optional: t('common.optional') })}
          value={value.max_attempts ? String(value.max_attempts) : ''}
          onChangeText={(typed) =>
            onChange({ ...value, max_attempts: Math.min(100, Number(typed.replace(/\D/g, ''))) || null })
          }
          placeholder={t('tests.maxAttemptsPlaceholder')}
          keyboardType="number-pad"
          maxLength={3}
          editable={!disabled}
        />
      </View>
      <View style={styles.field}>
        <Text style={[styles.label, { color: palette.textMuted }]}>{t('tests.resultsShown')}</Text>
        <OptionRow<ResultsShown>
          size="sm"
          choices={[
            { value: 'on_close', label: t('tests.resultsOnClose') },
            { value: 'after_last_attempt', label: t('tests.resultsAfterLast') },
            { value: 'after_submit', label: t('tests.resultsAfterSubmit') },
          ]}
          selected={shown}
          onSelect={(results_shown) => onChange({ ...value, results_shown })}
        />
        <Text style={[styles.hint, { color: palette.textMuted }]}>{t(HINTS[shown])}</Text>
        {problem ? <Banner tone="info">{t(problem)}</Banner> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.md },
  short: { width: 260, maxWidth: '100%' },
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  hint: { fontSize: 13, lineHeight: 19 },
});
