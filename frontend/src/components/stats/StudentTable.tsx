import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n, type TranslationKey } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import type { StatsThresholds, StudentFlag, StudentRow } from '../../types';
import Button from '../Button';
import { Badge } from '../TaskCard';
import { daysAgo, percent } from './format';
import Meter, { toneFor } from './Meter';

const FLAGS: Record<StudentFlag, TranslationKey> = {
  inactive: 'stats.flagInactive',
  low: 'stats.flagLow',
  dropping: 'stats.flagDropping',
};

type Props = {
  students: StudentRow[];
  thresholds: StatsThresholds;
  onOpen: (student: StudentRow) => void;
};

/**
 * One row per student, those needing attention first: no practice for a
 * week, low accuracy, or accuracy falling. Each opens that student's own
 * statistics.
 */
export default function StudentTable({ students, thresholds, onOpen }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const rows = [...students].sort(
    (a, b) => b.flags.length - a.flags.length || a.display_name.localeCompare(b.display_name),
  );

  if (!rows.length) {
    return <Text style={[styles.muted, { color: palette.textMuted }]}>{t('classes.noStudents')}</Text>;
  }

  return (
    <View style={styles.wrapper}>
      {rows.map((student) => {
        const trend =
          student.recent_accuracy !== null && student.previous_accuracy !== null
            ? student.recent_accuracy - student.previous_accuracy
            : null;
        const last = student.last_at ? daysAgo(student.last_at) : null;
        return (
          <View key={student.student_id} style={[styles.row, { borderColor: palette.border }]}>
            <View style={styles.who}>
              <Text style={[styles.name, { color: palette.text }]}>{student.display_name}</Text>
              <Text style={[styles.muted, { color: palette.textMuted }]}>
                @{student.username} ·{' '}
                {last === null
                  ? t('stats.neverPractised')
                  : last === 0
                    ? t('stats.lastToday')
                    : t('stats.lastDaysAgo', { count: last })}
              </Text>
              {student.flags.length ? (
                <View style={styles.flags}>
                  {student.flags.map((flag) => (
                    <Badge
                      key={flag}
                      tone={flag === 'inactive' ? 'muted' : 'danger'}
                      label={t(FLAGS[flag], { days: thresholds.inactive_days })}
                    />
                  ))}
                </View>
              ) : null}
            </View>

            <View style={styles.numbers}>
              <Text style={[styles.value, { color: palette.text }]}>
                {percent(student.accuracy, language)}
                {trend !== null ? (
                  <Text style={{ color: palette.textMuted }}>
                    {'  '}
                    {trend >= 0.05 ? '▲' : trend <= -0.05 ? '▼' : '–'} {Math.abs(Math.round(trend * 100))}
                  </Text>
                ) : null}
              </Text>
              <Meter value={student.accuracy} tone={toneFor(student.accuracy, thresholds)} height={6} />
              <Text style={[styles.muted, { color: palette.textMuted }]}>
                {t('stats.answersCount', { count: student.answers })} ·{' '}
                {t('stats.activeDaysCount', { count: student.active_days })} ·{' '}
                {t('stats.weakKanjiCount', { count: student.weak_kanji })}
              </Text>
            </View>

            <Button size="sm" variant="secondary" label={t('stats.open')} onPress={() => onOpen(student)} />
          </View>
        );
      })}
      <Text style={[styles.muted, { color: palette.textMuted }]}>
        {t('stats.trendHint', { days: thresholds.trend_days })}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.md },
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.lg,
    borderTopWidth: 1,
    paddingTop: spacing.md,
  },
  who: { flexGrow: 1, flexBasis: 200, gap: 2 },
  name: { fontSize: 16, fontWeight: '700' },
  muted: { fontSize: 13, lineHeight: 19 },
  flags: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs, marginTop: spacing.xs },
  numbers: { flexGrow: 1, flexBasis: 220, gap: 4 },
  value: { fontSize: 18, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
