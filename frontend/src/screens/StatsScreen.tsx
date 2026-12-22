import React, { useEffect, useState } from 'react';
import { ActivityIndicator } from 'react-native';

import { ApiError } from '../api/client';
import { fetchTestStats, STATS_WINDOWS } from '../api/stats';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import FocusPicker from '../components/FocusPicker';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import { longDay } from '../components/stats/format';
import QuestionTable from '../components/stats/QuestionTable';
import Report, { DEFAULT_FILTER } from '../components/stats/Report';
import { useFocus } from '../context/FocusContext';
import { usePreference } from '../hooks/usePreference';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { useTheme } from '../theme';
import type { TestStats } from '../types';

type Props = {
  /** One student of a class, for its teacher. */
  classroomId?: string;
  studentId?: string;
  /** A test's question analysis, for its author. */
  testId?: string;
};

/**
 * Statistics: how well someone is doing, what is hard and what is easy, and
 * which mistakes keep coming back. *My progress*, or a student's for their
 * teacher (a whole class's is a tab of the Classes page), or, with `testId`,
 * a test's question analysis.
 *
 * The numbers are worked out on the server, from every answer it has graded.
 * *My progress* still opens offline: every sync saves it for each period (for
 * all study, and for the class being studied for), and a view filtered to one
 * deck is saved whenever it is opened online, so offline the page shows the
 * saved copy with its date. The teacher's views need a connection (see the
 * route table).
 */
export default function StatsScreen({ classroomId, studentId, testId }: Props) {
  if (testId) return <TestAnalysis testId={testId} />;
  if (classroomId && studentId) return <StudentProgress classroomId={classroomId} studentId={studentId} />;
  return <MyProgress />;
}

/** Your own, for the class being studied for, on the filters last used for it. */
function MyProgress() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { focused } = useFocus();
  const [saved, save] = usePreference(focused === undefined ? null : (`progress:${focused?.id ?? 'all'}` as const));
  const days = STATS_WINDOWS.find((value) => value === saved?.days);

  return (
    <Screen>
      <PageHeader title={t('stats.myTitle')} subtitle={t('stats.mySubtitle')} />
      <FocusPicker />
      {focused === undefined || saved === undefined ? (
        <ActivityIndicator color={palette.primary} />
      ) : (
        <Report
          key={focused?.id ?? 'all'}
          focused={focused}
          filter={{ days: days ?? DEFAULT_FILTER.days, deckId: saved?.deck_id ?? null }}
          onFilter={(next) => save({ days: next.days, deck_id: next.deckId })}
        />
      )}
    </Screen>
  );
}

function StudentProgress({ classroomId, studentId }: { classroomId: string; studentId: string }) {
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const [filter, setFilter] = useState(DEFAULT_FILTER);

  return (
    <Screen>
      <Report
        classroomId={classroomId}
        studentId={studentId}
        filter={filter}
        onFilter={setFilter}
        header={(report) => (
          <PageHeader
            title={report?.subject.name ?? t('stats.studentTitle')}
            subtitle={
              report?.subject.joined_at
                ? t('stats.studentSubtitle', { date: longDay(report.subject.joined_at, language) })
                : undefined
            }
            action={
              <Button
                variant="secondary"
                label={t('stats.backToClass')}
                onPress={() => navigate('classes', { tab: 'progress' })}
              />
            }
          />
        )}
      />
    </Screen>
  );
}

/** A test's questions, for its author: which ones the class got wrong, and how. */
function TestAnalysis({ testId }: { testId: string }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const [stats, setStats] = useState<TestStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchTestStats(testId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setStats(result);
      })
      .catch((err) => {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      });
    return () => controller.abort();
  }, [testId, t]);

  return (
    <Screen>
      <PageHeader
        title={stats ? t('stats.testTitle', { title: stats.title }) : t('stats.testAnalysis')}
        subtitle={
          stats ? t('stats.testSubtitle', { papers: stats.submissions, students: stats.students }) : undefined
        }
        action={
          <Button
            variant="secondary"
            label={t('stats.backToTests')}
            onPress={() => navigate('classes', { tab: 'tests' })}
          />
        }
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {!stats && !error ? <ActivityIndicator color={palette.primary} /> : null}
      {stats ? (
        <>
          {stats.submissions === 0 ? <Banner>{t('stats.testEmpty')}</Banner> : null}
          <Card>
            <QuestionTable questions={stats.questions} />
          </Card>
        </>
      ) : null}
    </Screen>
  );
}
