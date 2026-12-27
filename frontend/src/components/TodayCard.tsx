import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { cachedCollection, type Wish } from '../api/cards';
import { useAuth } from '../context/AuthContext';
import { useSync } from '../context/SyncContext';
import { useStartSet } from '../hooks/useStartSet';
import { useToday } from '../hooks/useToday';
import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import Button from './Button';
import Card from './Card';
import { CountChip } from './CountPicker';
import ExerciseChip from './ExerciseChip';
import MemoryBars from './MemoryBars';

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
  const { status, version } = useSync();
  const wanted = useWanted(version);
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
            {wanted && !wanted.claimed ? (
              <Text style={text}>
                {wanted.ready
                  ? t('today.wantedReady', { kanji: wanted.card.face })
                  : t('today.wanted', {
                      kanji: wanted.card.face,
                      count: Math.min(wanted.progress, wanted.need),
                      need: wanted.need,
                    })}
              </Text>
            ) : null}
            <View style={styles.row}>
              {today.hasToday ? (
                <Button
                  variant={today.done ? 'secondary' : 'primary'}
                  label={t(today.done ? 'today.more' : 'today.start')}
                  onPress={start}
                />
              ) : null}
              {chip}
              <CountChip count={size} onChange={setSize} of={t('today.title')} />
            </View>
          </>
        )}
      </View>
    </Card>
  );
}

/**
 * Today's wanted card, from the collection the last sync kept on the device,
 * so it shows offline too; null while there is none.
 */
function useWanted(version: number): Wish | null {
  const { user } = useAuth();
  const [wanted, setWanted] = useState<Wish | null>(null);
  useEffect(() => {
    let live = true;
    void cachedCollection().then((copy) => {
      if (live) setWanted(user ? (copy?.collection.wanted ?? null) : null);
    });
    return () => {
      live = false;
    };
  }, [version, user]);
  return wanted;
}

const styles = StyleSheet.create({
  body: { gap: spacing.md },
  title: { fontSize: 22, fontWeight: '800' },
  done: { fontSize: 17, fontWeight: '600' },
  text: { fontSize: 15, lineHeight: 22 },
  memory: { gap: spacing.xs },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
});
