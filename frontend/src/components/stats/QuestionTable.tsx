import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { radius, spacing, useTheme } from '../../theme';
import type { QuestionStat } from '../../types';
import { percent } from './format';
import Meter, { toneFor } from './Meter';

const THRESHOLDS = { weak: 0.6, strong: 0.9 };

/**
 * A test's questions, each with how the class did on it and the wrong
 * answers given most often — the ones worth going through in a lesson.
 */
export default function QuestionTable({ questions }: { questions: QuestionStat[] }) {
  const { palette } = useTheme();
  const { t, language } = useI18n();

  return (
    <View style={styles.wrapper}>
      {questions.map((question, index) => (
        <View key={question.question_id} style={[styles.row, { borderColor: palette.border }]}>
          <View style={styles.head}>
            <Text style={[styles.number, { color: palette.textMuted }]}>{index + 1}.</Text>
            <View style={styles.grow}>
              <Text style={[styles.prompt, { color: palette.text }]}>{question.prompt}</Text>
              <Text style={[styles.muted, { color: palette.textMuted }]}>
                {t('stats.rightAnswer')}: {question.answer || '—'}
              </Text>
            </View>
            <Text style={[styles.value, { color: palette.text }]}>{percent(question.average, language)}</Text>
          </View>
          <Meter value={question.average} tone={toneFor(question.average, THRESHOLDS)} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {question.answers
              ? `${t('stats.answersCount', { count: question.answers })} · ${t('stats.fullyRight', {
                  value: percent(question.full_rate, language),
                })}`
              : t('stats.notAnsweredYet')}
          </Text>
          {question.wrong_answers.length ? (
            <View style={styles.wrong}>
              <Text style={[styles.label, { color: palette.textMuted }]}>{t('stats.commonWrong')}</Text>
              {question.wrong_answers.map((item) => (
                <View
                  key={item.given}
                  style={[styles.chip, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}
                >
                  <Text style={[styles.chipText, { color: palette.text }]}>
                    {item.given || t('stats.mistake.blank')} · {item.count}×
                  </Text>
                </View>
              ))}
            </View>
          ) : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.lg },
  row: { gap: spacing.xs, borderTopWidth: 1, paddingTop: spacing.md },
  head: { flexDirection: 'row', gap: spacing.md, alignItems: 'flex-start' },
  number: { fontSize: 15, fontWeight: '700', minWidth: 24 },
  grow: { flex: 1, gap: 2 },
  prompt: { fontSize: 17, fontWeight: '600' },
  value: { fontSize: 17, fontWeight: '700', fontVariant: ['tabular-nums'] },
  muted: { fontSize: 13, lineHeight: 19 },
  wrong: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  label: { fontSize: 12, fontWeight: '700' },
  chip: { borderWidth: 1, borderRadius: radius.sm, paddingHorizontal: spacing.sm, paddingVertical: 2 },
  chipText: { fontSize: 14 },
});
