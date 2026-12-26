import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { useLearning } from '../hooks/useLearning';
import { useFocus } from '../context/FocusContext';
import { useI18n } from '../i18n';
import { nextUnit, unitTitle } from '../lib/deckUnits';
import type { Schedule } from '../lib/schedule';
import { spacing, useTheme } from '../theme';
import type { DeckDetail } from '../types';
import Button from './Button';
import Card from './Card';
import OrderSetup from './OrderSetup';

type Props = { learning: ReturnType<typeof useLearning>; decks: DeckDetail[]; schedule: Schedule };

/**
 * What only the learner can decide, asked where it matters: the order and the
 * kanji to start from, once, and the next deck when the ones they learn are
 * known. Nothing new comes by itself. Not in a class, which has a plan.
 */
export default function LearningPrompt({ learning: choices, decks, schedule }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { focused } = useFocus();
  const [asking, setAsking] = useState(false);
  const { learning, undecided } = choices;
  if (focused !== null || learning === null || decks.length === 0) return null;
  const next = undecided ? null : nextUnit(decks, learning, schedule, meaningLanguage);
  if (!undecided && !next) return null;

  return (
    <Card>
      <View style={styles.block} testID="learning-prompt">
        <Text style={[styles.title, { color: palette.text }]}>
          {next ? t('order.nextTitle', { name: unitTitle(next, meaningLanguage) }) : t('order.title')}
        </Text>
        <Text style={[styles.text, { color: palette.textMuted }]}>{t(next ? 'order.nextHint' : 'order.ask')}</Text>
        <View style={styles.row}>
          {next ? (
            <Button label={t('order.nextStart')} onPress={() => choices.setActive(decks, [next.ref], true)} />
          ) : (
            <Button label={t('order.choose')} onPress={() => setAsking(true)} />
          )}
        </View>
        <OrderSetup visible={asking} decks={decks} schedule={schedule} onClose={() => setAsking(false)} onDecide={choices.decide} />
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  title: { fontSize: 18, fontWeight: '700' },
  text: { fontSize: 15, lineHeight: 22 },
  row: { flexDirection: 'row' },
});
