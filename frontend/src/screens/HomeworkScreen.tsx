import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import AssignmentCard, { isAssignmentDone } from '../components/AssignmentCard';
import Banner from '../components/Banner';
import Button from '../components/Button';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import TaskCard, { Badge, TaskGrid, gridItem } from '../components/TaskCard';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { cachedAssignments, cachedTests } from '../offline/cache';
import { pending } from '../offline/outbox';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import { canTeach, type Assignment, type TestForStudent } from '../types';

type Tab = 'homework' | 'tests';
type Status = 'all' | 'todo' | 'done';

type Props = { tab?: Tab };

/** An ISO timestamp as a short local date and time. */
function formatWhen(iso: string, language: string): string {
  return new Date(iso).toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/**
 * What has been set for you: homework on one tab, tests on the other.
 *
 * They are separate because they behave differently — homework has a deadline
 * and a pass mark and is chased, a test simply opens at a time and is sat.
 * Folding them into one list meant every card had to explain which kind it was.
 * They do share one card shape and one set of filters (class, done or not),
 * which carry over when you switch tabs.
 *
 * Offline-first: both lists come from the device straight away and are
 * refreshed when a sync brings new copies. Deck homework is played on the
 * device and handed in by the next sync; a teacher's test needs a connection,
 * because its answer key never leaves the server.
 */
export default function HomeworkScreen({ tab }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const { user } = useAuth();
  const { isOnline } = useNetwork();
  const { version } = useSync();
  const teacher = canTeach(user);
  //-- Finished attempts per assignment that are still waiting in the outbox.
  const [queued, setQueued] = useState<Record<string, number>>({});

  const { isWide } = useResponsive();
  const [active, setActive] = useState<Tab>(tab ?? 'homework');
  const [classFilter, setClassFilter] = useState<string>('all');
  const [status, setStatus] = useState<Status>('all');
  const [assignments, setAssignments] = useState<Assignment[] | null>(null);
  const [tests, setTests] = useState<TestForStudent[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);

  // The device's copies first, so the page is never empty offline…
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [homework, available, queue] = await Promise.all([
        cachedAssignments(),
        cachedTests(),
        pending(),
      ]);
      if (cancelled) return;
      if (homework) setAssignments((current) => current ?? homework);
      if (available && !teacher) setTests((current) => current ?? available);
      const counts: Record<string, number> = {};
      for (const op of queue) {
        const id = op.kind === 'practice.finished' ? (op.assignment_id as string | null) : null;
        if (id) counts[id] = (counts[id] ?? 0) + 1;
      }
      setQueued(counts);
    })();
    return () => {
      cancelled = true;
    };
  }, [teacher, version]);

  // …then the server's, when it can be reached (each call falls back to the
  // device's copy on its own when it cannot).
  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [homework, available] = await Promise.all([
          teaching.listAssignments(undefined, signal),
          // A teacher has no tests "set for them"; the call would just return [].
          teacher ? Promise.resolve([]) : teaching.listAvailableTests(signal),
        ]);
        if (signal?.aborted) return;
        setAssignments(homework);
        setTests(available);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [t, teacher],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, version]);

  const startAssignment = async (assignment: Assignment) => {
    setError(null);
    // Deck homework is played on the device, connection or not.
    if (assignment.kind === 'deck_practice' && assignment.deck_id) {
      navigate('quiz', {
        deckId: assignment.deck_id,
        mode: assignment.mode ?? 'tango_to_imi',
        assignmentId: assignment.id,
        questionCount: assignment.question_count ?? 10,
        // The part of the course the teacher set; the server checks it.
        lessonKeys: assignment.lesson_keys ?? undefined,
        maxLevel: assignment.max_level ?? undefined,
      });
      return;
    }
    setStarting(assignment.id);
    try {
      const session = await teaching.startAttempt(assignment.id);
      // The quiz screen picks the session up by id rather than creating one.
      navigate('quiz', { sessionId: session.id, assignmentId: assignment.id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setStarting(null);
    }
  };

  const startTest = async (test: TestForStudent) => {
    setError(null);
    setStarting(test.id);
    try {
      const session = await teaching.startTestAttempt(test.id);
      navigate('quiz', { sessionId: session.id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setStarting(null);
    }
  };

  // The classes to filter by: every class something has been set in, so the
  // filter works offline from the cached copies alone.
  const classes = useMemo(() => {
    const names = new Map<string, string>();
    for (const item of assignments ?? []) names.set(item.classroom_id, item.classroom_name);
    for (const test of tests ?? []) {
      test.classroom_ids.forEach((id, index) => names.set(id, test.classroom_names[index] ?? id));
    }
    return [...names]
      .map(([id, name]) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [assignments, tests]);
  // A class that has dropped out of the list (left, or archived) filters nothing.
  const inClass = classes.some((item) => item.id === classFilter) ? classFilter : 'all';

  const shownAssignments = (assignments ?? []).filter(
    (item) =>
      (inClass === 'all' || item.classroom_id === inClass) &&
      (status === 'all' || isAssignmentDone(item, teacher) === (status === 'done')),
  );
  // A test is done once it has been sat; it has no pass mark.
  const shownTests = (tests ?? []).filter(
    (test) =>
      (inClass === 'all' || test.classroom_ids.includes(inClass)) &&
      (status === 'all' || test.attempts > 0 === (status === 'done')),
  );

  return (
    <Screen>
      <PageHeader
        title={t('homework.title')}
        subtitle={teacher ? t('homework.subtitleTeacher') : t('homework.subtitleStudent')}
      />

      <View style={styles.toolbar}>
        {/* Teachers set tests rather than sit them, so the tab would always be
            empty for them — one list is the honest shape of their page. */}
        {teacher ? null : (
          <OptionRow<Tab>
            selected={active}
            onSelect={setActive}
            choices={[
              { value: 'homework', label: t('homework.tabHomework') },
              { value: 'tests', label: t('homework.tabTests') },
            ]}
          />
        )}
        <View style={styles.filters}>
          {/* With one class there is nothing to choose between. */}
          {classes.length > 1 ? (
            <View style={styles.filter}>
              <Text style={[styles.filterLabel, { color: palette.textMuted }]}>
                {t('homework.filterClass')}
              </Text>
              <View style={styles.filterChoices}>
                <OptionRow<string>
                  size="sm"
                  selected={inClass}
                  onSelect={setClassFilter}
                  choices={[
                    { value: 'all', label: t('homework.allClasses') },
                    ...classes.map((item) => ({ value: item.id, label: item.name })),
                  ]}
                />
              </View>
            </View>
          ) : null}
          <View style={styles.filter}>
            <Text style={[styles.filterLabel, { color: palette.textMuted }]}>
              {t('homework.filterStatus')}
            </Text>
            <OptionRow<Status>
              size="sm"
              selected={status}
              onSelect={setStatus}
              choices={[
                { value: 'all', label: t('homework.statusAll') },
                {
                  value: 'todo',
                  label: teacher ? t('homework.statusTodoTeacher') : t('homework.statusTodo'),
                },
                {
                  value: 'done',
                  label: teacher ? t('homework.statusDoneTeacher') : t('homework.statusDone'),
                },
              ]}
            />
          </View>
        </View>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}

      {active === 'homework' || teacher ? (
        assignments === null ? (
          <ActivityIndicator color={palette.primary} />
        ) : assignments.length === 0 ? (
          <Banner>{t('homework.none')}</Banner>
        ) : shownAssignments.length === 0 ? (
          <Banner>{t('homework.noneMatching')}</Banner>
        ) : (
          <TaskGrid wide={isWide}>
            {shownAssignments.map((item) => (
              <AssignmentCard
                key={item.id}
                style={isWide ? gridItem : undefined}
                assignment={item}
                isTeacher={teacher}
                showClass
                queued={queued[item.id] ?? 0}
                unavailableReason={
                  !teacher && !isOnline && item.kind === 'test'
                    ? t('homework.testNeedsConnection')
                    : null
                }
                onStart={
                  teacher || starting || (!isOnline && item.kind === 'test')
                    ? undefined
                    : () => startAssignment(item)
                }
              />
            ))}
          </TaskGrid>
        )
      ) : tests === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : tests.length === 0 ? (
        <Banner>{t('homework.noTests')}</Banner>
      ) : shownTests.length === 0 ? (
        <Banner>{t('homework.noneMatching')}</Banner>
      ) : (
        <TaskGrid wide={isWide}>
          {shownTests.map((test) => (
            <TaskCard
              key={test.id}
              style={isWide ? gridItem : undefined}
              eyebrow={test.classroom_names.join(', ')}
              title={test.title}
              badges={
                <>
                  {test.attempts > 0 ? <Badge tone="success" label={t('homework.satBadge')} /> : null}
                  {test.is_open ? null : <Badge tone="warning" label={t('homework.notOpenYet')} />}
                </>
              }
              actions={
                test.is_open && isOnline ? (
                  <Button
                    size="sm"
                    label={test.attempts > 0 ? t('homework.retake') : t('homework.start')}
                    onPress={() => startTest(test)}
                    loading={starting === test.id}
                    disabled={starting !== null}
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

              {/* Before it opens the student can see that it exists and when
                  — that is the point of showing a closed test at all. */}
              {test.available_from ? (
                <TaskCard.Meta tone={test.is_open ? 'muted' : 'warning'}>
                  {test.is_open
                    ? t('homework.openedAt', { when: formatWhen(test.available_from, language) })
                    : t('homework.opensAt', { when: formatWhen(test.available_from, language) })}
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

              {test.is_open && !isOnline ? (
                <TaskCard.Meta tone="warning">{t('homework.testNeedsConnection')}</TaskCard.Meta>
              ) : null}
            </TaskCard>
          ))}
        </TaskGrid>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  toolbar: { gap: spacing.md },
  filters: { flexDirection: 'row', flexWrap: 'wrap', rowGap: spacing.sm, columnGap: spacing.xl },
  filter: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, maxWidth: '100%' },
  // Lets a long row of class names wrap rather than run off a phone screen.
  filterChoices: { flexShrink: 1, minWidth: 0 },
  filterLabel: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  description: { fontSize: 14, lineHeight: 20 },
});
