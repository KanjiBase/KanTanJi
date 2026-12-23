import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { useResponsive } from '../../hooks/useResponsive';
import { useI18n } from '../../i18n';
import { useNavigation } from '../../navigation/NavigationContext';
import { cachedTests } from '../../offline/cache';
import { useTheme } from '../../theme';
import { isTemplate, type TestForStudent, type TestForTeacher } from '../../types';
import Banner from '../Banner';
import ConfirmDialog from '../ConfirmDialog';
import { TaskGrid, gridItem } from '../TaskCard';
import { StudentTestCard, TeacherTestCard, isTestClosed, isTestDoneByClass } from '../TestCards';
import StatusFilter, { type Status } from './StatusFilter';

type Props = {
  /** Show the tests the user wrote. */
  written: boolean;
  /** Show the tests set for the user. */
  set: boolean;
  /** Only this class's; null is every class, and a teacher's templates. */
  classroomId: string | null;
  status: Status;
  onStatus: (status: Status) => void;
};

/**
 * Tests: those a student can sit, or those a teacher wrote. A test opens at a
 * time and closes at another and is simply sat, where homework has a deadline
 * and a pass mark and is chased. A teacher who joined a colleague's class has both.
 *
 * A student's list is kept on the device; a teacher's is not, since it holds
 * the answers.
 */
export default function TestsTab({ written, set, classroomId, status, onStatus }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const both = written && set;
  const heading = (text: string) =>
    both ? <Text style={[styles.heading, { color: palette.text }]}>{text}</Text> : null;

  return (
    <>
      <StatusFilter
        selected={status}
        onSelect={onStatus}
        todoLabel={set ? t('homework.statusTodo') : t('homework.statusTodoTeacher')}
        doneLabel={set ? t('homework.statusDone') : t('homework.statusSatTeacher')}
      />
      {written ? (
        <>
          {heading(t('tests.written'))}
          <WrittenTests classroomId={classroomId} status={status} />
        </>
      ) : null}
      {set ? (
        <>
          {heading(t('tests.setForYou'))}
          <SetTests classroomId={classroomId} status={status} />
        </>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  heading: { fontSize: 20, fontWeight: '700' },
});

type ListProps = Pick<Props, 'classroomId' | 'status'>;

function useServerList<T>(fetch: (signal: AbortSignal | undefined) => Promise<T[]>) {
  const { t } = useI18n();
  const { version } = useSync();
  const [list, setList] = useState<T[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const answer = await fetch(signal);
        if (!signal?.aborted) setList(answer);
      } catch (err) {
        // Without a connection the page says so itself.
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        if (err instanceof ApiError && err.isNetworkError) return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [fetch, t],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, version]);

  return { list, setList, error, setError, load, version };
}

/** The tests set for the user, and sitting them. */
export function useSetTests() {
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isOnline } = useNetwork();
  const { list, setList, error, setError, version } = useServerList<TestForStudent>(teaching.listAvailableTests);
  const [starting, setStarting] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void cachedTests().then((saved) => {
      if (!cancelled && saved) setList((current) => current ?? saved);
    });
    return () => {
      cancelled = true;
    };
  }, [setList, version]);

  const start = async (test: TestForStudent) => {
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

  return { list, error, starting, start, isOnline };
}

/** Done once sat, and no longer to do once closed. */
export function isSetTestDone(test: TestForStudent): boolean | null {
  return test.attempts > 0 ? true : isTestClosed(test) ? null : false;
}

export function SetTestCards({ tests, items }: { tests: ReturnType<typeof useSetTests>; items: TestForStudent[] }) {
  const { navigate } = useNavigation();
  const { isWide } = useResponsive();
  const { starting, start, isOnline } = tests;
  return (
    <TaskGrid wide={isWide}>
      {items.map((test) => (
        <StudentTestCard
          key={test.id}
          style={isWide ? gridItem : undefined}
          test={test}
          isOnline={isOnline}
          starting={starting === test.id}
          busy={starting !== null}
          onStart={() => start(test)}
          onResults={isOnline ? () => navigate('results', { testId: test.id }) : undefined}
        />
      ))}
    </TaskGrid>
  );
}

function SetTests({ classroomId, status }: ListProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const tests = useSetTests();
  const { list, error, isOnline } = tests;
  const inClass = (list ?? []).filter((test) => classroomId === null || test.classroom_ids.includes(classroomId));
  const shown = inClass.filter((test) => status === 'all' || isSetTestDone(test) === (status === 'done'));

  return (
    <>
      {error ? <Banner tone="error">{error}</Banner> : null}
      {list === null ? (
        !isOnline ? (
          <Banner>{t('classes.needsConnection')}</Banner>
        ) : error ? null : (
          <ActivityIndicator color={palette.primary} />
        )
      ) : inClass.length === 0 ? (
        <Banner>{t('homework.noTests')}</Banner>
      ) : shown.length === 0 ? (
        <Banner>{t('homework.noneMatching')}</Banner>
      ) : (
        <SetTestCards tests={tests} items={shown} />
      )}
    </>
  );
}

function WrittenTests({ classroomId, status }: ListProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isOnline } = useNetwork();
  const { isWide } = useResponsive();
  const { list, error, setError, load } = useServerList<TestForTeacher>(teaching.listTests);
  const [notice, setNotice] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<TestForTeacher | null>(null);
  const [busy, setBusy] = useState(false);

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusy(true);
    setError(null);
    try {
      await teaching.deleteTest(deleting.id);
      setNotice(t('tests.deleted', { title: deleting.title }));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setDeleting(null);
      setBusy(false);
    }
  };

  // Done once everyone has sat it; a template is neither, so only under "All".
  const done = (test: TestForTeacher) => (isTemplate(test) ? null : isTestDoneByClass(test));
  const inClass = (list ?? []).filter((test) => classroomId === null || test.classroom_ids.includes(classroomId));
  const shown = inClass.filter((test) => status === 'all' || done(test) === (status === 'done'));
  const templates = (list ?? []).filter(isTemplate).length;

  return (
    <>
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {templates > 0 ? <Banner>{t('tests.newHintTemplates', { count: templates })}</Banner> : null}
      {list === null ? (
        !isOnline ? (
          <Banner>{t('homework.testsNeedConnection')}</Banner>
        ) : error ? null : (
          <ActivityIndicator color={palette.primary} />
        )
      ) : inClass.length === 0 ? (
        <Banner>{classroomId === null ? t('tests.none') : t('classes.noTests')}</Banner>
      ) : shown.length === 0 ? (
        <Banner>{t('homework.noneMatching')}</Banner>
      ) : (
        <TaskGrid wide={isWide}>
          {shown.map((test) => (
            <TeacherTestCard
              key={test.id}
              style={isWide ? gridItem : undefined}
              test={test}
              onEdit={() => navigate('testEditor', { testId: test.id })}
              onUseTemplate={() => navigate('testEditor', { templateId: test.id })}
              onAnalyse={() => navigate('stats', { testId: test.id })}
              onDelete={() => {
                setNotice(null);
                setDeleting(test);
              }}
            />
          ))}
        </TaskGrid>
      )}

      <ConfirmDialog
        visible={deleting !== null}
        title={t('tests.deleteTitle')}
        message={t('tests.deleteConfirm', { title: deleting?.title ?? '' })}
        confirmLabel={busy ? t('common.loading') : t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={confirmDelete}
      />
    </>
  );
}
