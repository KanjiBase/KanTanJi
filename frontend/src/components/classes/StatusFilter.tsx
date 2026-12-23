import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import OptionRow from '../OptionRow';

export type Status = 'all' | 'todo' | 'done';

type Props = {
  selected: Status;
  onSelect: (status: Status) => void;
  todoLabel: string;
  doneLabel: string;
};

/** Done or not: the same filter for homework and tests, which word it differently. */
export default function StatusFilter({ selected, onSelect, todoLabel, doneLabel }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  return (
    <View style={styles.row}>
      <Text style={[styles.label, { color: palette.textMuted }]}>{t('homework.filterStatus')}</Text>
      <OptionRow<Status>
        size="sm"
        selected={selected}
        onSelect={onSelect}
        choices={[
          { value: 'all', label: t('homework.statusAll') },
          { value: 'todo', label: todoLabel },
          { value: 'done', label: doneLabel },
        ]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexShrink: 1, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  label: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
});
