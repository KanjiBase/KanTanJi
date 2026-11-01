import React from 'react';
import { StyleSheet, Text, View, type ViewStyle } from 'react-native';

import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import type { Assignment } from '../types';
import Button from './Button';
import TaskCard, { Badge } from './TaskCard';

type Props = {
  assignment: Assignment;
  isTeacher: boolean;
  onStart?: () => void;
  onDelete?: () => void;
  /** Attempts finished on this device that have not reached the server yet. */
  queued?: number;
  /** Why it cannot be started right now (for example, it needs a connection). */
  unavailableReason?: string | null;
  /** Name the class above the title: on a list mixing classes, not inside one. */
  showClass?: boolean;
  style?: ViewStyle;
};

function formatDate(value: string, language: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

/** Whether the homework counts as done: passed, or for the teacher, passed by the whole class. */
export function isAssignmentDone(assignment: Assignment, isTeacher: boolean): boolean {
  if (isTeacher) {
    const size = assignment.class_size ?? 0;
    return size > 0 && (assignment.passed_count ?? 0) >= size;
  }
  return Boolean(assignment.my_submission?.passed);
}

export default function AssignmentCard({
  assignment,
  isTeacher,
  onStart,
  onDelete,
  queued = 0,
  unavailableReason = null,
  showClass = false,
  style,
}: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();

  const submission = assignment.my_submission;
  const overdue =
    assignment.due_at !== null &&
    new Date(assignment.due_at).getTime() < Date.now() &&
    !submission?.passed;

  return (
    <TaskCard
      style={style}
      eyebrow={showClass ? assignment.classroom_name : null}
      title={assignment.title}
      badges={
        <>
          {submission?.passed ? (
            <Badge tone="success" label={t('homework.passedBadge')} />
          ) : submission ? (
            <Badge tone="danger" label={t('homework.notPassedBadge')} />
          ) : null}
          {submission?.late ? <Badge tone="warning" label={t('homework.lateBadge')} /> : null}
          {overdue && !submission ? <Badge tone="danger" label={t('homework.overdue')} /> : null}
        </>
      }
      actions={
        onStart || onDelete ? (
          <>
            {onStart ? (
              <Button
                size="sm"
                label={submission ? t('homework.retake') : t('homework.start')}
                onPress={onStart}
              />
            ) : null}
            {onDelete ? (
              <Button size="sm" label={t('common.delete')} variant="ghost" onPress={onDelete} />
            ) : null}
          </>
        ) : null
      }
      footer={
        isTeacher && assignment.submissions && assignment.submissions.length > 0 ? (
          <View style={[styles.results, { borderTopColor: palette.border }]}>
            {assignment.submissions.map((row) => (
              <View key={row.student_id} style={styles.resultRow}>
                <Text style={[styles.resultName, { color: palette.text }]}>{row.display_name}</Text>
                <Text
                  style={[styles.resultScore, { color: row.passed ? palette.success : palette.textMuted }]}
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
        ) : null
      }
    >
      {assignment.instructions ? (
        <Text style={[styles.instructions, { color: palette.textMuted }]} numberOfLines={3}>
          {assignment.instructions}
        </Text>
      ) : null}

      <TaskCard.Meta>
        {assignment.kind === 'test'
          ? `${t('homework.kindTest')}: ${assignment.test_title ?? ''}`
          : `${t('homework.kindDeck')}: ${assignment.deck_title ?? ''}`}
        {' · '}
        {t('homework.passMarkValue', { percent: Math.round(assignment.min_pass_rate * 100) })}
      </TaskCard.Meta>

      <TaskCard.Meta tone={overdue ? 'danger' : 'muted'}>
        {assignment.due_at
          ? t('homework.due', { date: formatDate(assignment.due_at, language) })
          : t('homework.noDeadline')}
      </TaskCard.Meta>

      {isTeacher ? (
        <TaskCard.Meta>
          {t('homework.classProgress', {
            passed: assignment.passed_count ?? 0,
            total: assignment.class_size ?? 0,
          })}
          {assignment.submissions && assignment.submissions.length > 0
            ? ''
            : ` · ${t('homework.noSubmissions')}`}
        </TaskCard.Meta>
      ) : (
        <TaskCard.Meta>
          {submission
            ? t('homework.yourBest', {
                score: submission.best_score,
                max: submission.max_score,
                percent: Math.round(submission.best_pass_rate * 100),
              })
            : t('homework.notAttempted')}
        </TaskCard.Meta>
      )}

      {queued > 0 ? (
        <TaskCard.Meta tone="primary">{t('homework.queuedAttempts', { count: queued })}</TaskCard.Meta>
      ) : null}
      {unavailableReason ? <TaskCard.Meta tone="warning">{unavailableReason}</TaskCard.Meta> : null}
    </TaskCard>
  );
}

const styles = StyleSheet.create({
  instructions: { fontSize: 14, lineHeight: 20 },
  results: { borderTopWidth: 1, paddingTop: spacing.sm, gap: spacing.xs },
  resultRow: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  resultName: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
  resultScore: { fontSize: 13 },
});
