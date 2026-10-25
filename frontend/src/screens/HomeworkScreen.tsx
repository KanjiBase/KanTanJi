import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import AssignmentCard from '../components/AssignmentCard';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { cachedAssignments, cachedTests } from '../offline/cache';
import { pending } from '../offline/outbox';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import { canTeach, type Assignment, type TestForStudent } from '../types';

type Tab = 'homework' | 'tests';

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

  const [active, setActive] = useState<Tab>(tab ?? 'homework');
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

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('homework.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {teacher ? t('homework.subtitleTeacher') : t('homework.subtitleStudent')}
        </Text>
      </View>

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

      {error ? <Banner tone="error">{error}</Banner> : null}

      {active === 'homework' || teacher ? (
        assignments === null ? (
          <ActivityIndicator color={palette.primary} />
        ) : assignments.length === 0 ? (
          <Banner>{t('homework.none')}</Banner>
        ) : (
          <View style={styles.list}>
            {assignments.map((item) => (
              <View key={item.id} style={styles.item}>
                <Text style={[styles.className, { color: palette.textMuted }]}>
                  {item.classroom_name}
                </Text>
                <AssignmentCard
                  assignment={item}
                  isTeacher={teacher}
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
              </View>
            ))}
          </View>
        )
      ) : tests === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : tests.length === 0 ? (
        <Banner>{t('homework.noTests')}</Banner>
      ) : (
        <View style={styles.list}>
          {tests.map((test) => (
            <Card key={test.id}>
              <View style={styles.cardBody}>
                <View style={styles.headRow}>
                  <Text style={[styles.testTitle, { color: palette.text }]} numberOfLines={2}>
                    {test.title}
                  </Text>
                  {test.is_open ? null : (
                    <View style={[styles.tag, { backgroundColor: palette.warningSoft }]}>
                      <Text style={[styles.tagText, { color: palette.warning }]}>
                        {t('homework.notOpenYet')}
                      </Text>
                    </View>
                  )}
                </View>

                {test.description ? (
                  <Text style={[styles.muted, { color: palette.textMuted }]}>
                    {test.description}
                  </Text>
                ) : null}

                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  {t('tests.summary', { count: test.question_count, points: test.total_points })}
                </Text>

                {/* Before it opens the student can see that it exists and when
                    — that is the point of showing a closed test at all. */}
                {test.available_from ? (
                  <Text
                    style={[
                      styles.meta,
                      { color: test.is_open ? palette.textMuted : palette.warning },
                    ]}
                  >
                    {test.is_open
                      ? t('homework.openedAt', {
                          when: formatWhen(test.available_from, language),
                        })
                      : t('homework.opensAt', {
                          when: formatWhen(test.available_from, language),
                        })}
                  </Text>
                ) : null}

                {test.attempts > 0 ? (
                  <Text style={[styles.meta, { color: palette.success }]}>
                    {t('homework.testBest', {
                      score: test.best_score ?? 0,
                      max: test.total_points,
                      count: test.attempts,
                    })}
                  </Text>
                ) : null}

                {test.is_open && !isOnline ? (
                  <Banner>{t('homework.testNeedsConnection')}</Banner>
                ) : test.is_open ? (
                  <Button
                    label={test.attempts > 0 ? t('homework.retake') : t('homework.start')}
                    onPress={() => startTest(test)}
                    loading={starting === test.id}
                    disabled={starting !== null}
                  />
                ) : (
                  <Banner>{t('homework.comeBackLater')}</Banner>
                )}
              </View>
            </Card>
          ))}
        </View>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  meta: { fontSize: 13 },
  list: { gap: spacing.lg },
  item: { gap: spacing.xs },
  cardBody: { gap: spacing.sm },
  headRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  testTitle: { fontSize: 19, fontWeight: '700', flexShrink: 1 },
  tag: { borderRadius: radius.pill, paddingVertical: 2, paddingHorizontal: spacing.sm },
  tagText: { fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5 },
  className: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
});
