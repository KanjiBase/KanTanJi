import React from 'react';
import { StyleSheet, Text, type ViewStyle } from 'react-native';

import * as teaching from '../api/teaching';
import { useI18n } from '../i18n';
import { isPast, shortWhen } from '../lib/when';
import { useTheme } from '../theme';
import { isTemplate, type TestForStudent, type TestForTeacher } from '../types';
import AttemptsPanel from './AttemptsPanel';
import Button from './Button';
import TaskCard, { Badge } from './TaskCard';

/** Whether a test can no longer be started: the server said so, or the deadline has passed since. */
export function isTestClosed(test: { due_at?: string | null; is_closed?: boolean }): boolean {
  return Boolean(test.is_closed) || isPast(test.due_at);
}

/** For the teacher: done once everyone it is set for has sat it. */
export function isTestDoneByClass(test: TestForTeacher): boolean {
  return test.class_size > 0 && test.sat_count >= test.class_size;
}

/** One of the teacher's tests, with who has sat it. */
export function TeacherTestCard({
  test,
  onEdit,
  onUseTemplate,
  onDelete,
  onAnalyse,
  style,
}: {
  test: TestForTeacher;
  onEdit: () => void;
  onUseTemplate: () => void;
  onDelete: () => void;
  /** Opens the question analysis; offered once someone has sat it. */
  onAnalyse?: () => void;
  style?: ViewStyle;
}) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const template = isTemplate(test);
  const closed = isTestClosed(test);

  return (
    <TaskCard
      style={style}
      title={test.title}
      tags={template ? [] : test.classroom_names}
      badges={
        <>
          {template ? <Badge tone="warning" label={t('tests.templateTag')} /> : null}
          {!template && closed ? <Badge tone="muted" label={t('homework.closedBadge')} /> : null}
        </>
      }
      actions={
        <>
          <Button size="sm" variant="secondary" label={t('common.edit')} onPress={onEdit} />
          {onAnalyse && test.sat_count > 0 ? (
            <Button size="sm" variant="secondary" label={t('stats.questionAnalysis')} onPress={onAnalyse} />
          ) : null}
          {template ? (
            <Button size="sm" variant="secondary" label={t('tests.useTemplate')} onPress={onUseTemplate} />
          ) : null}
          <Button size="sm" variant="danger" label={t('common.delete')} onPress={onDelete} />
        </>
      }
      footer={
        // Who has sat it — the same information homework gives, minus the
        // pass mark and lateness a test does not have.
        !template && test.results.length > 0 ? (
          <AttemptsPanel
            rows={test.results.map((row) => ({
              student_id: row.student_id,
              display_name: row.display_name,
              summary: `${row.best_score} / ${row.max_score} · ${t('homework.attempts', { count: row.attempts })}`,
            }))}
            loadAttempts={(studentId) => teaching.listTestAttempts(test.id, studentId)}
          />
        ) : null
      }
    >
      {test.description ? (
        <Text style={[styles.description, { color: palette.textMuted }]} numberOfLines={3}>
          {test.description}
        </Text>
      ) : null}

      <TaskCard.Meta>
        {t('tests.summary', { count: test.question_count, points: test.total_points })}
      </TaskCard.Meta>

      {template ? <TaskCard.Meta>{t('tests.templateMeta')}</TaskCard.Meta> : null}

      {test.available_from ? (
        <TaskCard.Meta tone="primary">
          {t('tests.opensAt', { when: shortWhen(test.available_from, language) })}
        </TaskCard.Meta>
      ) : null}
      {test.due_at ? (
        <TaskCard.Meta tone={closed ? 'muted' : 'primary'}>
          {closed
            ? t('tests.closedAt', { when: shortWhen(test.due_at, language) })
            : t('tests.closesAt', { when: shortWhen(test.due_at, language) })}
        </TaskCard.Meta>
      ) : null}

      {template ? null : (
        <TaskCard.Meta>
          {t('tests.satProgress', { sat: test.sat_count, total: test.class_size })}
          {test.results.length > 0 ? '' : ` · ${t('tests.nobodySatYet')}`}
        </TaskCard.Meta>
      )}
    </TaskCard>
  );
}

/** A test set for the student: when it opens and closes, and how they did. */
export function StudentTestCard({
  test,
  isOnline,
  starting,
  busy,
  onStart,
  style,
}: {
  test: TestForStudent;
  isOnline: boolean;
  starting: boolean;
  /** Something else is starting: hold this button. */
  busy: boolean;
  onStart: () => void;
  style?: ViewStyle;
}) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const closed = isTestClosed(test);
  const startable = test.is_open && !closed;

  return (
    <TaskCard
      style={style}
      title={test.title}
      tags={test.classroom_names}
      badges={
        <>
          {test.attempts > 0 ? <Badge tone="success" label={t('homework.satBadge')} /> : null}
          {test.is_open ? null : <Badge tone="warning" label={t('homework.notOpenYet')} />}
          {closed ? <Badge tone="muted" label={t('homework.closedBadge')} /> : null}
        </>
      }
      actions={
        startable && isOnline ? (
          <Button
            size="sm"
            label={test.attempts > 0 ? t('homework.retake') : t('homework.start')}
            onPress={onStart}
            loading={starting}
            disabled={busy}
          />
        ) : null
      }
    >
      {test.description ? (
        <Text style={[styles.description, { color: palette.textMuted }]} numberOfLines={3}>
          {test.description}
        </Text>
      ) : null}

      <TaskCard.Meta>
        {t('tests.summary', { count: test.question_count, points: test.total_points })}
      </TaskCard.Meta>

      {/* Before it opens the student can see that it exists and when — that
          is the point of showing a closed test at all. */}
      {test.available_from && !closed ? (
        <TaskCard.Meta tone={test.is_open ? 'muted' : 'warning'}>
          {test.is_open
            ? t('homework.openedAt', { when: shortWhen(test.available_from, language) })
            : t('homework.opensAt', { when: shortWhen(test.available_from, language) })}
        </TaskCard.Meta>
      ) : null}
      {test.due_at ? (
        <TaskCard.Meta tone={closed ? 'muted' : 'warning'}>
          {closed
            ? t('tests.closedAt', { when: shortWhen(test.due_at, language) })
            : t('tests.closesAt', { when: shortWhen(test.due_at, language) })}
        </TaskCard.Meta>
      ) : null}

      <TaskCard.Meta tone={test.attempts > 0 ? 'success' : 'muted'}>
        {test.attempts > 0
          ? t('homework.testBest', {
              score: test.best_score ?? 0,
              max: test.total_points,
              count: test.attempts,
            })
          : t('homework.notAttempted')}
      </TaskCard.Meta>

      {startable && !isOnline ? (
        <TaskCard.Meta tone="warning">{t('homework.testNeedsConnection')}</TaskCard.Meta>
      ) : null}
    </TaskCard>
  );
}

const styles = StyleSheet.create({
  description: { fontSize: 14, lineHeight: 20 },
});
