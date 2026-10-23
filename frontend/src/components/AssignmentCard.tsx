import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { Assignment } from '../types';
import Button from './Button';
import Card from './Card';

type Props = {
  assignment: Assignment;
  isTeacher: boolean;
  onStart?: () => void;
  onDelete?: () => void;
  /** Attempts finished on this device that have not reached the server yet. */
  queued?: number;
  /** Why it cannot be started right now (for example, it needs a connection). */
  unavailableReason?: string | null;
};

function formatDate(value: string, language: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export default function AssignmentCard({
  assignment,
  isTeacher,
  onStart,
  onDelete,
  queued = 0,
  unavailableReason = null,
}: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();

  const submission = assignment.my_submission;
  const overdue =
    assignment.due_at !== null &&
    new Date(assignment.due_at).getTime() < Date.now() &&
    !submission?.passed;

  return (
    <Card>
      <View style={styles.body}>
        <View style={styles.headRow}>
          <Text style={[styles.title, { color: palette.text }]}>{assignment.title}</Text>
          <View style={styles.badges}>
            {submission?.passed ? (
              <Badge tone="success" label={t('homework.passedBadge')} />
            ) : submission ? (
              <Badge tone="danger" label={t('homework.notPassedBadge')} />
            ) : null}
            {submission?.late ? <Badge tone="warning" label={t('homework.lateBadge')} /> : null}
            {overdue && !submission ? (
              <Badge tone="danger" label={t('homework.overdue')} />
            ) : null}
          </View>
        </View>

        {assignment.instructions ? (
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {assignment.instructions}
          </Text>
        ) : null}

        <Text style={[styles.meta, { color: palette.textMuted }]}>
          {assignment.kind === 'test'
            ? `${t('homework.kindTest')}: ${assignment.test_title ?? ''}`
            : `${t('homework.kindDeck')}: ${assignment.deck_title ?? ''}`}
          {' · '}
          {t('homework.passMarkValue', { percent: Math.round(assignment.min_pass_rate * 100) })}
        </Text>

        <Text style={[styles.meta, { color: overdue ? palette.danger : palette.textMuted }]}>
          {assignment.due_at
            ? t('homework.due', { date: formatDate(assignment.due_at, language) })
            : t('homework.noDeadline')}
        </Text>

        {isTeacher ? (
          <>
            <Text style={[styles.meta, { color: palette.textMuted }]}>
              {t('homework.classProgress', {
                passed: assignment.passed_count ?? 0,
                total: assignment.class_size ?? 0,
              })}
            </Text>
            {assignment.submissions && assignment.submissions.length > 0 ? (
              <View style={[styles.results, { borderTopColor: palette.border }]}>
                {assignment.submissions.map((row) => (
                  <View key={row.student_id} style={styles.resultRow}>
                    <Text style={[styles.resultName, { color: palette.text }]}>
                      {row.display_name}
                    </Text>
                    <Text
                      style={[
                        styles.resultScore,
                        { color: row.passed ? palette.success : palette.textMuted },
                      ]}
                    >
                      {row.best_score} / {row.max_score} ·{' '}
                      {t('homework.attempts', { count: row.attempts })}
                      {/* Its time came from the student's device, so lateness
                          rests on that clock — the teacher should know. */}
                      {row.offline ? ` · ${t('homework.doneOffline')}` : ''}
                    </Text>
                  </View>
                ))}
              </View>
            ) : (
              <Text style={[styles.meta, { color: palette.textMuted }]}>
                {t('homework.noSubmissions')}
              </Text>
            )}
          </>
        ) : (
          <Text style={[styles.meta, { color: palette.textMuted }]}>
            {submission
              ? t('homework.yourBest', {
                  score: submission.best_score,
                  max: submission.max_score,
                  percent: Math.round(submission.best_pass_rate * 100),
                })
              : t('homework.notAttempted')}
          </Text>
        )}

        {queued > 0 ? (
          <Text style={[styles.meta, { color: palette.primary }]}>
            {t('homework.queuedAttempts', { count: queued })}
          </Text>
        ) : null}
        {unavailableReason ? (
          <Text style={[styles.meta, { color: palette.warning }]}>{unavailableReason}</Text>
        ) : null}

        <View style={styles.actions}>
          {onStart ? (
            <Button
              label={submission ? t('homework.retake') : t('homework.start')}
              onPress={onStart}
            />
          ) : null}
          {onDelete ? (
            <Button label={t('common.delete')} variant="ghost" onPress={onDelete} />
          ) : null}
        </View>
      </View>
    </Card>
  );
}

function Badge({ tone, label }: { tone: 'success' | 'danger' | 'warning'; label: string }) {
  const { palette } = useTheme();
  const colors = {
    success: [palette.successSoft, palette.success],
    danger: [palette.dangerSoft, palette.danger],
    warning: [palette.warningSoft, palette.warning],
  } as const;
  const [background, text] = colors[tone];
  return (
    <View style={[styles.badge, { backgroundColor: background }]}>
      <Text style={[styles.badgeText, { color: text }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  body: { gap: spacing.sm },
  headRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    flexWrap: 'wrap',
  },
  title: { fontSize: 18, fontWeight: '700', flexShrink: 1 },
  badges: { flexDirection: 'row', gap: spacing.xs },
  badge: { borderRadius: radius.pill, paddingVertical: 2, paddingHorizontal: spacing.sm },
  badgeText: { fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5 },
  muted: { fontSize: 14, lineHeight: 20 },
  meta: { fontSize: 13, lineHeight: 19 },
  results: { borderTopWidth: 1, paddingTop: spacing.sm, gap: spacing.xs, marginTop: spacing.xs },
  resultRow: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  resultName: { fontSize: 14, fontWeight: '600' },
  resultScore: { fontSize: 13 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, marginTop: spacing.xs },
});
