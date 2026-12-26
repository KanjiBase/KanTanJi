import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import type { BundleChoice } from '../lib/preferences';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import { CountChip } from './CountPicker';
import ExerciseChip from './ExerciseChip';

type Props = {
  title: string;
  hint: string;
  onStart: () => void;
  /** Left out where the exercise is not a choice. */
  choice?: BundleChoice;
  onChoice?: (choice: BundleChoice) => void;
  /** Whether that exercise has something to ask here; null when there is nothing to ask about at all. */
  canStart?: boolean | null;
  /** How many it asks. */
  count?: number;
  onCount?: (count: number) => void;
  /** Below the buttons, such as a way to the list behind it. */
  children?: React.ReactNode;
  testID?: string;
};

/** A set to start with one tap, in the exercise last chosen for it. */
export default function PracticeTile({ title, hint, onStart, choice, onChoice, canStart = true, count, onCount, children, testID }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View testID={testID} style={[styles.tile, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      <View style={styles.text}>
        <Text accessibilityRole="header" style={[styles.title, { color: palette.text }]}>{title}</Text>
        <Text style={[styles.hint, { color: palette.textMuted }]}>{hint}</Text>
        {canStart !== false ? null : <Text style={[styles.hint, { color: palette.text }]}>{t('practice.nothingThisWay')}</Text>}
      </View>
      <View style={styles.actions}>
        <Button size="sm" variant="secondary" label={t('today.start')} accessibilityLabel={`${t('today.start')}: ${title}`} disabled={!canStart} onPress={onStart} />
        {choice && onChoice ? <ExerciseChip choice={choice} onChange={onChoice} of={title} /> : null}
        {count && onCount ? <CountChip count={count} onChange={onCount} of={title} /> : null}
      </View>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    flexGrow: 1,
    flexBasis: 280,
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.lg,
    padding: spacing.lg,
    justifyContent: 'space-between',
  },
  text: { gap: spacing.xs },
  title: { fontSize: 17, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
});
