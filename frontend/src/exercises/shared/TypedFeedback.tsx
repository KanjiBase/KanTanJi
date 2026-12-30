import React, { type ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import Card from '../../components/Card';
import KanaDiff from '../../components/KanaDiff';
import { useI18n } from '../../i18n';
import { formatScore } from '../../lib/score';
import { spacing, useTheme } from '../../theme';
import type { FeedbackProps } from './types';

/** How a typed answer compares with the right one, and below it what the exercise adds. */
export default function TypedFeedback({ result, children }: FeedbackProps & { children: ReactNode }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <Card>
      <View style={styles.block}>
        <View style={styles.verdictRow}>
          <Text style={[styles.verdict, { color: palette.text }]}>
            {result.score >= result.points
              ? t('quiz.correct')
              : result.score > 0
                ? t('quiz.halfPoint')
                : t('quiz.notQuite')}
          </Text>
          <Text style={[styles.points, { color: palette.primary }]}>+{formatScore(result.score)}</Text>
        </View>
        <KanaDiff diff={result.diff} expectedText={result.expected_text ?? ''} />
        {children}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.lg },
  verdictRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  verdict: { fontSize: 18, fontWeight: '700', flexShrink: 1 },
  points: { fontSize: 18, fontWeight: '800' },
});
