import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { badWhen, dayWhen, parseWhen } from '../../lib/when';
import { spacing, useTheme } from '../../theme';
import type { UnitOpening } from '../../types';
import OptionRow from '../OptionRow';
import TextField from '../TextField';

type Props = {
  opening: UnitOpening;
  /** As typed. */
  opensAt: string;
  onOpening: (opening: UnitOpening) => void;
  onOpensAt: (value: string) => void;
  dateLabel: string;
  disabled?: boolean;
};

/** When a unit opens to students: at once, at a time, or once the teacher says when. */
export default function OpeningPicker({ opening, opensAt, onOpening, onOpensAt, dateLabel, disabled }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const when = parseWhen(opensAt);

  return (
    <View style={styles.field}>
      <Text style={[styles.label, { color: palette.textMuted }]}>{t('curriculum.opening')}</Text>
      <OptionRow<UnitOpening>
        selected={opening}
        onSelect={onOpening}
        choices={[
          { value: 'now', label: t('curriculum.openingNow') },
          { value: 'at', label: t('curriculum.openingAt') },
          { value: 'later', label: t('curriculum.openingLater') },
        ]}
      />
      {opening === 'at' ? (
        <View style={styles.date}>
          <TextField
            label={dateLabel}
            value={opensAt}
            onChangeText={onOpensAt}
            placeholder={t('tests.availableFromPlaceholder')}
            autoCorrect={false}
            editable={!disabled}
            errorText={badWhen(opensAt) ? t('tests.badTime') : null}
          />
          {when ? <Text style={[styles.hint, { color: palette.textMuted }]}>{dayWhen(when, language)}</Text> : null}
        </View>
      ) : opening === 'later' ? (
        <Text style={[styles.hint, { color: palette.textMuted }]}>{t('curriculum.openingLaterHint')}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  date: { width: '100%', maxWidth: 420, gap: spacing.xs },
  hint: { fontSize: 14, lineHeight: 20 },
});
