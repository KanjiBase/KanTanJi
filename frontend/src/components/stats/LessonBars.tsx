import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { lessonNameOf } from '../../lib/languages';
import { spacing, useTheme } from '../../theme';
import type { LessonStat, StatsThresholds } from '../../types';
import { percent } from './format';
import Meter, { toneFor } from './Meter';

/** A course's lessons in order, each with how its kanji are going. */
export default function LessonBars({
  lessons,
  thresholds,
}: {
  lessons: LessonStat[];
  thresholds: StatsThresholds;
}) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();

  return (
    <View style={styles.wrapper}>
      {lessons.map((lesson) => (
        <View key={lesson.key} style={styles.row} accessible>
          <View style={styles.head}>
            <Text style={[styles.name, { color: palette.text }]}>{lessonNameOf(lesson, meaningLanguage)}</Text>
            <Text style={[styles.value, { color: palette.text }]}>{percent(lesson.accuracy, language)}</Text>
          </View>
          <Meter value={lesson.accuracy} tone={toneFor(lesson.accuracy, thresholds)} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {[
              t('stats.lessonPractised', { count: lesson.practised, total: lesson.kanji_count }),
              t('stats.answersCount', { count: lesson.answers }),
              lesson.weak ? t('stats.weakKanjiCount', { count: lesson.weak }) : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.lg },
  row: { gap: 4 },
  head: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  name: { fontSize: 15, fontWeight: '700' },
  value: { fontSize: 15, fontWeight: '700', fontVariant: ['tabular-nums'] },
  muted: { fontSize: 13, lineHeight: 19 },
});
