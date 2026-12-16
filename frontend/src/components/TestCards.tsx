import React from 'react';
import { StyleSheet, Text, type ViewStyle } from 'react-native';

import * as teaching from '../api/teaching';
import { useI18n, type I18nValue } from '../i18n';
import { isPast, shortWhen } from '../lib/when';
import { useTheme } from '../theme';
import {
  isTemplate,
  type ResultsRelease,
  type ResultsShown,
  type TestForStudent,
  type TestForTeacher,
} from '../types';
import AttemptsPanel from './AttemptsPanel';
import Button from './Button';
import TaskCard, { Badge } from './TaskCard';

/** Whether a test can no longer be started: the server said so, or the deadline has passed since. */
export function isTestClosed(test: { due_at?: string | null; is_closed?: boolean }): boolean {
  return Boolean(test.is_closed) || isPast(test.due_at);
}

/** When a student will see their answers, while they cannot yet; null once they can. */
export function releaseNote(
  release: ResultsRelease | null | undefined,
  t: I18nValue['t'],
  language: string,
): string | null {
  if (!release || release.shown) return null;
  if (release.rule === 'after_last_attempt') {
    return t('results.shownAfterLast', {
      used: release.attempts_used,
      max: release.max_attempts ?? 0,
    });
  }
  return release.shown_at
    ? t('results.shownAt', { when: shortWhen(release.shown_at, language) })
    : t('results.shownOnClose');
}

/** Attempts left under a limit; null when there is none. */
export function attemptsLeft(release: ResultsRelease | null | undefined): number | null {
  if (!release || release.max_attempts == null) return null;
  return Math.max(0, release.max_attempts - release.attempts_used);
}

/** The attempts line: how many are left, or that all are used; null with no limit. */
export function attemptsNote(
  release: ResultsRelease | null | undefined,
  t: I18nValue['t'],
): string | null {
  const left = attemptsLeft(release);
  if (left === null || !release) return null;
  return left === 0
    ? t('results.attemptsUsedUp', { max: release.max_attempts ?? 0 })
    : t('results.attemptsLeft', { left, max: release.max_attempts ?? 0 });
}

/** For the teacher: how a test may be sat, in a line. */
export function rulesNote(
  test: { max_attempts?: number | null; results_shown?: ResultsShown | null },
  t: I18nValue['t'],
): string {
  const attempts = test.max_attempts
    ? t('tests.attemptsLimit', { count: test.max_attempts })
    : t('tests.attemptsUnlimited');
  const answers =
    test.results_shown === 'after_submit'
      ? t('tests.answersAfterSubmit')
      : test.results_shown === 'after_last_attempt'
        ? t('tests.answersAfterLast')
        : t('tests.answersOnClose');
  return `${attempts} · ${answers}`;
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
      <TaskCard.Meta>{rulesNote(test, t)}</TaskCard.Meta>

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
  onResults,
  style,
}: {
  test: TestForStudent;
  isOnline: boolean;
  starting: boolean;
  /** Something else is starting: hold this button. */
  busy: boolean;
  onStart: () => void;
  /** Opens your answers; given once you have sat it (and are online). */
  onResults?: () => void;
  style?: ViewStyle;
}) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const closed = isTestClosed(test);
  const usedUp = attemptsLeft(test.release) === 0;
  const startable = test.is_open && !closed && !usedUp;
  const canStart = startable && isOnline;
  // Your answers stay readable after the test closes, once the test's rule
  // lets them out.
  const canReview = test.attempts > 0 && onResults !== undefined && test.release?.shown !== false;
  const attemptsLine = attemptsNote(test.release, t);
  const waiting = test.attempts > 0 ? releaseNote(test.release, t, language) : null;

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
        canStart || canReview ? (
          <>
            {canStart ? (
              <Button
                size="sm"
                label={test.attempts > 0 ? t('homework.retake') : t('homework.start')}
                onPress={onStart}
                loading={starting}
                disabled={busy}
              />
            ) : null}
            {canReview ? (
              <Button size="sm" variant="secondary" label={t('results.seeAnswers')} onPress={onResults} />
            ) : null}
          </>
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
      {attemptsLine ? (
        <TaskCard.Meta tone={usedUp ? 'muted' : 'primary'}>{attemptsLine}</TaskCard.Meta>
      ) : null}
      {waiting ? <TaskCard.Meta tone="primary">{waiting}</TaskCard.Meta> : null}

      {startable && !isOnline ? (
        <TaskCard.Meta tone="warning">{t('homework.testNeedsConnection')}</TaskCard.Meta>
      ) : null}
    </TaskCard>
  );
}

const styles = StyleSheet.create({
  description: { fontSize: 14, lineHeight: 20 },
});
