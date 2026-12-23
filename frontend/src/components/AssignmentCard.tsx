import React from 'react';
import { StyleSheet, Text, View, type ViewStyle } from 'react-native';

import * as teaching from '../api/teaching';
import { useI18n } from '../i18n';
import { homeworkDone } from '../lib/homework';
import { isPast, shortWhen } from '../lib/when';
import { HomeworkPart } from '../steps/parts';
import { getKind } from '../steps/registry';
import { spacing, useTheme } from '../theme';
import { assignmentClasses, type Assignment } from '../types';
import AttemptsPanel from './AttemptsPanel';
import Button from './Button';
import type { useHomework } from './classes/HomeworkTab';
import TaskCard, { Badge } from './TaskCard';

type Props = {
  assignment: Assignment;
  /** What a student does its parts with; left out for its teacher, who sees what they are. */
  desk?: ReturnType<typeof useHomework>;
  onEdit?: () => void;
  onDelete?: () => void;
  style?: ViewStyle;
};

/** Whether the homework counts as done: passed, or for the teacher, passed by the whole class. */
export function isAssignmentDone(assignment: Assignment, isTeacher: boolean): boolean {
  if (isTeacher) {
    const size = assignment.class_size ?? 0;
    return size > 0 && (assignment.passed_count ?? 0) >= size;
  }
  return Boolean(assignment.my_submission?.passed);
}

export default function AssignmentCard({ assignment, desk, onEdit, onDelete, style }: Props) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();
  const isTeacher = desk === undefined;
  const { parts, my_submission: submission } = assignment;
  const overdue = isPast(assignment.due_at) && !submission?.passed;
  const submissions = assignment.submissions ?? [];
  const several = parts.length > 1;
  const names = new Map(
    parts.map((part) => [part.id, getKind(part.kind)?.name(part, { t, language: meaningLanguage }) ?? part.title]),
  );

  return (
    <TaskCard
      style={style}
      title={assignment.title}
      tags={assignmentClasses(assignment).names}
      badges={
        <>
          {submission?.passed ? (
            <Badge tone="success" label={t('homework.passedBadge')} />
          ) : submission?.handed_in ?? submission ? (
            <Badge tone="danger" label={t('homework.notPassedBadge')} />
          ) : null}
          {submission?.late ? <Badge tone="warning" label={t('homework.lateBadge')} /> : null}
          {overdue && !submission ? <Badge tone="danger" label={t('homework.overdue')} /> : null}
        </>
      }
      actions={
        onEdit || onDelete ? (
          <>
            {onEdit ? <Button size="sm" variant="secondary" label={t('common.edit')} onPress={onEdit} /> : null}
            {onDelete ? <Button size="sm" variant="danger" label={t('common.delete')} onPress={onDelete} /> : null}
          </>
        ) : null
      }
      footer={
        desk ? (
          <View style={[styles.parts, { borderTopColor: palette.border }]}>
            {parts.map((part) => (
              <HomeworkPart key={part.id} part={part} homework={assignment} desk={desk} />
            ))}
          </View>
        ) : submissions.length > 0 ? (
          <AttemptsPanel
            partName={several ? (id) => names.get(id ?? '') : undefined}
            rows={submissions.map((row) => ({
              student_id: row.student_id,
              display_name: row.display_name,
              summary: [
                several
                  ? t('homework.partsDone', { done: (row.parts ?? []).filter((one) => one.passed).length, total: homeworkDone(assignment).total })
                  : `${row.best_score} / ${row.max_score}`,
                t('homework.attempts', { count: row.attempts }),
                // The latest attempt's time came from the student's device, so
                // lateness rests on that clock — the teacher should know.
                row.offline ? t('homework.doneOffline') : null,
              ].filter(Boolean).join(' · '),
              good: row.passed,
            }))}
            loadAttempts={(studentId) => teaching.listAssignmentAttempts(assignment.id, studentId)}
          />
        ) : null
      }
    >
      {assignment.instructions ? (
        <Text style={[styles.instructions, { color: palette.textMuted }]} numberOfLines={3}>
          {assignment.instructions}
        </Text>
      ) : null}

      {isTeacher
        ? parts.map((part) => (
            <TaskCard.Meta key={part.id}>
              {[names.get(part.id), getKind(part.kind)?.detail(part, { t, language: meaningLanguage })].filter(Boolean).join(' · ')}
            </TaskCard.Meta>
          ))
        : null}
      <TaskCard.Meta>
        {t(several && assignment.pass_rule === 'total' ? 'homework.averageValue' : 'homework.passMarkValue', {
          percent: Math.round(assignment.min_pass_rate * 100),
        })}
      </TaskCard.Meta>
      <TaskCard.Meta tone={overdue ? 'danger' : 'muted'}>
        {assignment.due_at
          ? t('homework.due', { date: shortWhen(assignment.due_at, language) })
          : t('homework.noDeadline')}
      </TaskCard.Meta>

      {isTeacher ? (
        <TaskCard.Meta>
          {t('homework.classProgress', {
            passed: assignment.passed_count ?? 0,
            total: assignment.class_size ?? 0,
          })}
          {submissions.length > 0 ? '' : ` · ${t('homework.noSubmissions')}`}
        </TaskCard.Meta>
      ) : several ? (
        <TaskCard.Meta>{t('homework.partsDone', homeworkDone(assignment))}</TaskCard.Meta>
      ) : null}
    </TaskCard>
  );
}

const styles = StyleSheet.create({
  instructions: { fontSize: 14, lineHeight: 20 },
  parts: { borderTopWidth: 1, paddingTop: spacing.sm, gap: spacing.xs },
});
