import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { useSync } from '../context/SyncContext';
import { useStartSet } from '../hooks/useStartSet';
import { useToday } from '../hooks/useToday';
import { useI18n } from '../i18n';
import { SET_SIZES, type SetSize } from '../lib/today';
import { spacing, useTheme } from '../theme';
import Button from './Button';
import Card from './Card';
import ExerciseChip from './ExerciseChip';
import MemoryBars from './MemoryBars';
import OptionRow from './OptionRow';

/** How long one answer takes, about. */
const MINUTES_EACH = 0.3;

type Props = {
  practice: ReturnType<typeof useToday>;
  /** Show what is known, and how firmly, above the button. */
  memory?: boolean;
};

/**
 * Today's small set, in the exercise chosen for it. It never says how much
 * waits, nor for how long (PRINCIPLES.md, 9): there is a small set, or it is
 * done. The bars count what is known.
 */
export default function TodayCard({ practice, memory = false }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { status } = useSync();
  const startSet = useStartSet();
  const { today, size, setSize, choiceOf, setChoice } = practice;
  const choice = choiceOf('review');
  const start = () => startSet({ set: 'today', size, choice });
  const text = [styles.text, { color: palette.textMuted }];
  const chip = <ExerciseChip choice={choice} onChange={(next) => setChoice('review', next)} of={t('today.title')} />;

  return (
    <Card>
      <View style={styles.body} testID="today">
        <Text accessibilityRole="header" style={[styles.title, { color: palette.text }]}>{t('today.title')}</Text>
        {today === null || (!today.hasDecks && status === 'syncing') ? (
          <ActivityIndicator color={palette.primary} />
        ) : !today.hasDecks ? (
          <Text style={text}>{t('today.noDecks')}</Text>
        ) : (
          <>
            {memory && today.levels.some((count) => count > 0) ? (
              <View style={styles.memory}>
                <Text style={text}>{t('memory.title')}</Text>
                <MemoryBars counts={today.levels} />
              </View>
            ) : null}
            {today.done ? (
              <View>
                <Text style={[styles.done, { color: palette.text }]}>{t('today.done')}</Text>
                <Text style={text}>{t('today.doneBody')}</Text>
              </View>
            ) : (
              <Text style={text}>
                {today.hasToday
                  ? t('today.body', { minutes: Math.max(1, Math.round(size * MINUTES_EACH)) })
                  : t(choice.mode ? 'practice.nothingThisWay' : 'today.nothing')}
              </Text>
            )}
            <View style={styles.row}>
              {today.hasToday ? (
                <Button
                  variant={today.done ? 'secondary' : 'primary'}
                  label={t(today.done ? 'today.more' : 'today.start')}
                  onPress={start}
                />
              ) : null}
              {chip}
              {today.hasToday && !today.done ? (
                <View accessibilityRole="radiogroup" accessibilityLabel={t('today.size')}>
                  <OptionRow<`${SetSize}`>
                    size="sm"
                    selected={`${size}`}
                    onSelect={(value) => setSize(Number(value) as SetSize)}
                    choices={SET_SIZES.map((one) => ({ value: `${one}`, label: String(one) }))}
                  />
                </View>
              ) : null}
            </View>
          </>
        )}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  body: { gap: spacing.md },
  title: { fontSize: 22, fontWeight: '800' },
  done: { fontSize: 17, fontWeight: '600' },
  text: { fontSize: 15, lineHeight: 22 },
  memory: { gap: spacing.xs },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
});
