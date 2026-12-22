import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { fetchDeck } from '../api/decks';
import * as teaching from '../api/teaching';
import AssignmentCard, { isAssignmentDone } from '../components/AssignmentCard';
import Banner from '../components/Banner';
import Button from '../components/Button';
import ConfirmDialog from '../components/ConfirmDialog';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import { TaskGrid, gridItem } from '../components/TaskCard';
import {
  StudentTestCard,
  TeacherTestCard,
  attemptsLeft,
  isTestClosed,
  isTestDoneByClass,
} from '../components/TestCards';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useResponsive } from '../hooks/useResponsive';
import { DEFAULT_MODE } from '../exercises/registry';
import { useI18n } from '../i18n';
import { isPast } from '../lib/when';
import { cachedAssignments, cachedTests, getOfflineDeck } from '../offline/cache';
import { pending } from '../offline/outbox';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import {
  assignmentClasses,
  canTeach,
  isTemplate,
  type Assignment,
  type DeckDetail,
  type TestForStudent,
  type TestForTeacher,
} from '../types';

/**
 * Homework setting a test whose answers come out on closing: past its
 * deadline nobody may start it, since the answers are out (the server refuses too).
 */
function testHomeworkClosed(item: Assignment): boolean {
  return item.release?.rule === 'on_close' && isPast(item.due_at);
}

type Tab = 'homework' | 'tests';
type Status = 'all' | 'todo' | 'done';

type Props = { tab?: Tab };

/** Something waiting on a yes before it is deleted. */
type Deleting =
  | { kind: 'homework'; id: string; title: string }
  | { kind: 'test'; id: string; title: string };

/**
 * Homework on one tab, tests on the other — for students and teachers alike.
 *
 * They are separate because they behave differently — homework has a deadline
 * and a pass mark and is chased, a test opens at a time and closes at another
 * and is simply sat. They do share one card shape and one set of filters
 * (class, done or not), which carry over when you switch tabs.
 *
 * A student sees what has been set for them and starts it from here. A teacher
 * sees what they have set, with each class's results folded into the card, and
 * edits, copies or deletes it; writing new homework or a new test is a page of
 * its own, reached from the button in the header.
 *
 * Offline-first for students: both lists come from the device straight away
 * and are refreshed when a sync brings new copies. Deck homework is played on
 * the device and handed in by the next sync; a teacher's test needs a
 * connection, because its answer key never leaves the server.
 */
export default function HomeworkScreen({ tab }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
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
  const [ownTests, setOwnTests] = useState<TestForTeacher[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<Deleting | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (tab) setActive(tab);
  }, [tab]);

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
        const [homework, available, own] = await Promise.all([
          teaching.listAssignments(undefined, signal),
          // A teacher has no tests "set for them"; they have tests they wrote.
          teacher ? Promise.resolve([]) : teaching.listAvailableTests(signal),
          // Not kept on the device, so offline there are none to show — which
          // must not stop the homework tab from refreshing.
          teacher
            ? teaching.listTests(signal).catch((err) => {
                if (signal?.aborted || !(err instanceof ApiError && err.isNetworkError)) throw err;
                return null;
              })
            : Promise.resolve(null),
        ]);
        if (signal?.aborted) return;
        setAssignments(homework);
        setTests(available);
        setOwnTests(own);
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

  // The decks a student's homework practises, each read once: what a card says
  // about its languages comes from the words themselves.
  const [homeworkDecks, setHomeworkDecks] = useState<Record<string, DeckDetail>>({});
  const deckIds = teacher
    ? ''
    : [...new Set((assignments ?? []).map((item) => (item.kind === 'deck_practice' ? item.deck_id : null)))]
        .filter(Boolean)
        .sort()
        .join('\t');
  useEffect(() => {
    if (!deckIds) return;
    const controller = new AbortController();
    void Promise.all(
      deckIds.split('\t').map(async (id) => {
        // A copy from before decks named their languages says nothing about them.
        const local = await getOfflineDeck(id);
        if (local?.languages) return local;
        // Without the deck the card offers no languages; starting reports what is wrong.
        return fetchDeck(id, controller.signal).catch(() => local);
      }),
    ).then((decks) => {
      if (controller.signal.aborted) return;
      setHomeworkDecks(Object.fromEntries(decks.flatMap((deck) => (deck ? [[deck.id, deck]] : []))));
    });
    return () => controller.abort();
  }, [deckIds, version]);

  const startAssignment = async (assignment: Assignment, language?: string) => {
    setError(null);
    // Deck homework is played on the device, connection or not.
    if (assignment.kind === 'deck_practice' && assignment.deck_id) {
      navigate('quiz', {
        deckId: assignment.deck_id,
        mode: assignment.mode ?? DEFAULT_MODE,
        assignmentId: assignment.id,
        questionCount: assignment.question_count ?? 10,
        // The part of the course the teacher set; the server checks it.
        lessonKeys: assignment.lesson_keys ?? undefined,
        maxLevel: assignment.max_level ?? undefined,
        labels: assignment.labels ?? undefined,
        meaningLanguage: language,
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

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusy(true);
    setError(null);
    try {
      if (deleting.kind === 'homework') await teaching.deleteAssignment(deleting.id);
      else await teaching.deleteTest(deleting.id);
      setNotice(t('tests.deleted', { title: deleting.title }));
      setDeleting(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const testList: (TestForStudent | TestForTeacher)[] | null = teacher ? ownTests : tests;

  // The classes to filter by: every class something has been set in, so the
  // filter works offline from the cached copies alone.
  const classes = useMemo(() => {
    const names = new Map<string, string>();
    for (const item of assignments ?? []) {
      const { ids, names: labels } = assignmentClasses(item);
      ids.forEach((id, index) => names.set(id, labels[index] ?? id));
    }
    for (const test of testList ?? []) {
      test.classroom_ids.forEach((id, index) => names.set(id, test.classroom_names[index] ?? id));
    }
    return [...names]
      .map(([id, name]) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [assignments, testList]);
  // A class that has dropped out of the list (left, or archived) filters nothing.
  const inClass = classes.some((item) => item.id === classFilter) ? classFilter : 'all';

  const shownAssignments = (assignments ?? []).filter(
    (item) =>
      (inClass === 'all' || assignmentClasses(item).ids.includes(inClass)) &&
      (status === 'all' || isAssignmentDone(item, teacher) === (status === 'done')),
  );
  // For a student a test is done once sat, and no longer to do once closed.
  // For the teacher it is done once everyone has sat it; a template is
  // neither, so it shows only under "All".
  const testDone = (test: TestForStudent | TestForTeacher): boolean | null =>
    teacher
      ? isTemplate(test)
        ? null
        : isTestDoneByClass(test as TestForTeacher)
      : (test as TestForStudent).attempts > 0
        ? true
        : isTestClosed(test)
          ? null
          : false;
  const shownTests = (testList ?? []).filter(
    (test) =>
      (inClass === 'all' || test.classroom_ids.includes(inClass)) &&
      (status === 'all' || testDone(test) === (status === 'done')),
  );

  const templates = teacher ? (ownTests ?? []).filter(isTemplate).length : 0;

  return (
    <Screen>
      <PageHeader
        title={t('homework.title')}
        subtitle={
          teacher
            ? active === 'tests' && templates > 0
              ? `${t('homework.subtitleTeacher')} ${t('tests.newHintTemplates', { count: templates })}`
              : t('homework.subtitleTeacher')
            : t('homework.subtitleStudent')
        }
        action={
          teacher ? (
            active === 'homework' ? (
              <Button label={t('homework.new')} onPress={() => navigate('homeworkEditor')} />
            ) : (
              <Button label={t('tests.new')} onPress={() => navigate('testEditor')} />
            )
          ) : null
        }
      />

      <View style={styles.toolbar}>
        <OptionRow<Tab>
          selected={active}
          onSelect={setActive}
          choices={[
            { value: 'homework', label: t('homework.tabHomework') },
            { value: 'tests', label: t('homework.tabTests') },
          ]}
        />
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
                  label: teacher
                    ? active === 'tests'
                      ? t('homework.statusSatTeacher')
                      : t('homework.statusDoneTeacher')
                    : t('homework.statusDone'),
                },
              ]}
            />
          </View>
        </View>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {active === 'homework' ? (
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
                queued={queued[item.id] ?? 0}
                unavailableReason={
                  !teacher && item.kind === 'test' && testHomeworkClosed(item)
                    ? t('homework.closedForAnswers')
                    : !teacher && !isOnline && item.kind === 'test'
                      ? t('homework.testNeedsConnection')
                      : null
                }
                deck={item.deck_id ? homeworkDecks[item.deck_id] : null}
                onStart={
                  teacher ||
                  starting ||
                  (!isOnline && item.kind === 'test') ||
                  (item.kind === 'test' && (testHomeworkClosed(item) || attemptsLeft(item.release) === 0))
                    ? undefined
                    : (chosen) => startAssignment(item, chosen)
                }
                // A test's papers are kept on the server; deck practice keeps none.
                // Offered once the test's rule lets them out.
                onResults={
                  !teacher &&
                  isOnline &&
                  item.kind === 'test' &&
                  item.my_submission &&
                  item.release?.shown !== false
                    ? () => navigate('results', { assignmentId: item.id })
                    : undefined
                }
                onEdit={
                  teacher ? () => navigate('homeworkEditor', { assignmentId: item.id }) : undefined
                }
                onDelete={
                  teacher
                    ? () => {
                        setNotice(null);
                        setDeleting({ kind: 'homework', id: item.id, title: item.title });
                      }
                    : undefined
                }
              />
            ))}
          </TaskGrid>
        )
      ) : testList === null ? (
        teacher && !isOnline ? (
          <Banner>{t('homework.testsNeedConnection')}</Banner>
        ) : (
          <ActivityIndicator color={palette.primary} />
        )
      ) : testList.length === 0 ? (
        <Banner>{teacher ? t('tests.none') : t('homework.noTests')}</Banner>
      ) : shownTests.length === 0 ? (
        <Banner>{t('homework.noneMatching')}</Banner>
      ) : (
        <TaskGrid wide={isWide}>
          {shownTests.map((test) =>
            teacher ? (
              <TeacherTestCard
                key={test.id}
                style={isWide ? gridItem : undefined}
                test={test as TestForTeacher}
                onEdit={() => navigate('testEditor', { testId: test.id })}
                onUseTemplate={() => navigate('testEditor', { templateId: test.id })}
                onAnalyse={() => navigate('stats', { testId: test.id })}
                onDelete={() => {
                  setNotice(null);
                  setDeleting({ kind: 'test', id: test.id, title: test.title });
                }}
              />
            ) : (
              <StudentTestCard
                key={test.id}
                style={isWide ? gridItem : undefined}
                test={test as TestForStudent}
                isOnline={isOnline}
                starting={starting === test.id}
                busy={starting !== null}
                onStart={() => startTest(test as TestForStudent)}
                onResults={isOnline ? () => navigate('results', { testId: test.id }) : undefined}
              />
            ),
          )}
        </TaskGrid>
      )}

      <ConfirmDialog
        visible={deleting !== null}
        title={deleting?.kind === 'test' ? t('tests.deleteTitle') : t('homework.deleteTitle')}
        message={
          deleting?.kind === 'test'
            ? t('tests.deleteConfirm', { title: deleting.title })
            : t('homework.deleteConfirm', { title: deleting?.title ?? '' })
        }
        confirmLabel={busy ? t('common.loading') : t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={confirmDelete}
      />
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
});
