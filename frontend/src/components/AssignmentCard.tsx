import React, { useMemo, useState } from 'react';
import { StyleSheet, Text, View, type ViewStyle } from 'react-native';

import * as teaching from '../api/teaching';
import { useI18n } from '../i18n';
import { allowedLanguages, homeworkLanguage, homeworkWords } from '../lib/homeworkLanguage';
import { languageName, titleOf } from '../lib/languages';
import { isPast, shortWhen } from '../lib/when';
import { useTheme } from '../theme';
import { assignmentClasses, type Assignment, type DeckDetail } from '../types';
import AttemptsPanel from './AttemptsPanel';
import Button from './Button';
import OptionRow from './OptionRow';
import TaskCard, { Badge } from './TaskCard';
import { attemptsNote, releaseNote, rulesNote } from './TestCards';

type Props = {
  assignment: Assignment;
  isTeacher: boolean;
  /** With the language chosen on the card, for deck homework that offers one. */
  onStart?: (language?: string) => void;
  /** The deck it practises, where the device has it: what each language would ask. */
  deck?: DeckDetail | null;
  /** Opens your answers: homework that sets a test, once handed in. */
  onResults?: () => void;
  onEdit?: () => void;
  onDelete?: () => void;
  /** Attempts finished on this device that have not reached the server yet. */
  queued?: number;
  /** Why it cannot be started right now (for example, it needs a connection). */
  unavailableReason?: string | null;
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

export default function AssignmentCard({
  assignment,
  isTeacher,
  onStart,
  deck = null,
  onResults,
  onEdit,
  onDelete,
  queued = 0,
  unavailableReason = null,
  style,
}: Props) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();

  const submission = assignment.my_submission;
  const overdue = isPast(assignment.due_at) && !submission?.passed;
  const submissions = assignment.submissions ?? [];
  // Homework that sets a test follows the test's limit and its time to show answers.
  const isTest = assignment.kind === 'test';
  const attemptsLine = isTest && !isTeacher ? attemptsNote(assignment.release, t) : null;
  const waiting = isTest && submission ? releaseNote(assignment.release, t, language) : null;

  const [switchedTo, setSwitchedTo] = useState<string | null>(null);
  const languages = !isTeacher && assignment.kind === 'deck_practice' ? allowedLanguages(assignment, deck) : [];
  const chosen =
    switchedTo && languages.includes(switchedTo)
      ? switchedTo
      : homeworkLanguage(languages, meaningLanguage);
  const words = useMemo(
    () => (deck && chosen ? homeworkWords(deck, assignment, chosen) : null),
    [deck, assignment, chosen],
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
          ) : submission ? (
            <Badge tone="danger" label={t('homework.notPassedBadge')} />
          ) : null}
          {submission?.late ? <Badge tone="warning" label={t('homework.lateBadge')} /> : null}
          {overdue && !submission ? <Badge tone="danger" label={t('homework.overdue')} /> : null}
        </>
      }
      actions={
        onStart || onResults || onEdit || onDelete ? (
          <>
            {onStart ? (
              <Button
                size="sm"
                label={submission ? t('homework.retake') : t('homework.start')}
                disabled={words !== null && !words.canStart}
                onPress={() => onStart(chosen ?? undefined)}
              />
            ) : null}
            {onResults ? (
              <Button size="sm" variant="secondary" label={t('results.seeAnswers')} onPress={onResults} />
            ) : null}
            {onEdit ? (
              <Button size="sm" variant="secondary" label={t('common.edit')} onPress={onEdit} />
            ) : null}
            {onDelete ? (
              <Button size="sm" variant="danger" label={t('common.delete')} onPress={onDelete} />
            ) : null}
          </>
        ) : null
      }
      footer={
        isTeacher && submissions.length > 0 ? (
          <AttemptsPanel
            rows={submissions.map((row) => ({
              student_id: row.student_id,
              display_name: row.display_name,
              summary:
                `${row.best_score} / ${row.max_score} · ${t('homework.attempts', { count: row.attempts })}` +
                // The latest attempt's time came from the student's device, so
                // lateness rests on that clock — the teacher should know.
                (row.offline ? ` · ${t('homework.doneOffline')}` : ''),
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

      <TaskCard.Meta>
        {assignment.kind === 'test'
          ? `${t('homework.kindTest')}: ${assignment.test_title ?? ''}`
          : `${t('homework.kindDeck')}: ${titleOf(
              { title: assignment.deck_title ?? '', titles: assignment.deck_titles },
              meaningLanguage,
            )}`}
        {' · '}
        {t('homework.passMarkValue', { percent: Math.round(assignment.min_pass_rate * 100) })}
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

      {chosen && onStart ? (
        <View style={styles.language}>
          {languages.length > 1 ? (
            <>
              <TaskCard.Meta>{t('homework.meaningsIn')}</TaskCard.Meta>
              <OptionRow<string>
                size="sm"
                selected={chosen}
                onSelect={setSwitchedTo}
                choices={languages.map((code) => ({ value: code, label: languageName(code, t) }))}
              />
            </>
          ) : null}
          {words && !words.canStart ? (
            <TaskCard.Meta tone="warning">
              {t('homework.nothingInLanguage', { language: languageName(chosen, t) })}
            </TaskCard.Meta>
          ) : words && words.missing > 0 ? (
            <TaskCard.Meta tone="warning">
              {t('homework.missingInLanguage', {
                missing: words.missing,
                total: words.total,
                language: languageName(chosen, t),
              })}
            </TaskCard.Meta>
          ) : null}
        </View>
      ) : null}

      {isTest && isTeacher ? <TaskCard.Meta>{rulesNote(assignment, t)}</TaskCard.Meta> : null}
      {attemptsLine ? <TaskCard.Meta tone="primary">{attemptsLine}</TaskCard.Meta> : null}
      {waiting ? <TaskCard.Meta tone="primary">{waiting}</TaskCard.Meta> : null}

      {queued > 0 ? (
        <TaskCard.Meta tone="primary">{t('homework.queuedAttempts', { count: queued })}</TaskCard.Meta>
      ) : null}
      {unavailableReason ? <TaskCard.Meta tone="warning">{unavailableReason}</TaskCard.Meta> : null}
    </TaskCard>
  );
}

const styles = StyleSheet.create({
  instructions: { fontSize: 14, lineHeight: 20 },
  language: { gap: 6 },
});
