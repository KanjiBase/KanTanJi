import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator } from 'react-native';

import { ApiError } from '../../api/client';
import { fetchDeck } from '../../api/decks';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { DEFAULT_MODE } from '../../exercises/registry';
import { useResponsive } from '../../hooks/useResponsive';
import { useI18n } from '../../i18n';
import { isPast } from '../../lib/when';
import { useNavigation } from '../../navigation/NavigationContext';
import { cachedAssignments, getOfflineDeck } from '../../offline/cache';
import { pending } from '../../offline/outbox';
import { useTheme } from '../../theme';
import { assignmentClasses, isOwnHomework, type Assignment, type DeckDetail } from '../../types';
import AssignmentCard, { isAssignmentDone } from '../AssignmentCard';
import Banner from '../Banner';
import ConfirmDialog from '../ConfirmDialog';
import { TaskGrid, gridItem } from '../TaskCard';
import { attemptsLeft } from '../TestCards';
import StatusFilter, { type Status } from './StatusFilter';

type Props = {
  /** Whether all of it is the user's own to set, which words the filter. */
  teacher: boolean;
  /** Only this class's; null is every class. */
  classroomId: string | null;
  status: Status;
  onStatus: (status: Status) => void;
};

/**
 * Homework setting a test whose answers come out on closing: past its
 * deadline nobody may start it, since the answers are out (the server refuses too).
 */
function testHomeworkClosed(item: Assignment): boolean {
  return item.release?.rule === 'on_close' && isPast(item.due_at);
}

/** The homework the user has or has set, and starting it. */
export function useHomework() {
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isOnline } = useNetwork();
  const { version } = useSync();

  const [assignments, setAssignments] = useState<Assignment[] | null>(null);
  //-- Finished attempts per assignment that are still waiting in the outbox.
  const [queued, setQueued] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  // The device's copy first, so the page is never empty offline…
  useEffect(() => {
    let cancelled = false;
    void Promise.all([cachedAssignments(), pending()]).then(([homework, queue]) => {
      if (cancelled) return;
      if (homework) setAssignments((current) => current ?? homework);
      const counts: Record<string, number> = {};
      for (const op of queue) {
        const id = op.kind === 'practice.finished' ? (op.assignment_id as string | null) : null;
        if (id) counts[id] = (counts[id] ?? 0) + 1;
      }
      setQueued(counts);
    });
    return () => {
      cancelled = true;
    };
  }, [version]);

  // …then the server's, when it can be reached (the call falls back to the
  // device's copy on its own when it cannot).
  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const homework = await teaching.listAssignments(undefined, signal);
        if (!signal?.aborted) setAssignments(homework);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [t],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, version]);

  // The decks a student's homework practises, each read once: what a card says
  // about its languages comes from the words themselves.
  const [homeworkDecks, setHomeworkDecks] = useState<Record<string, DeckDetail>>({});
  const deckIds = [
    ...new Set(
      (assignments ?? []).map((item) =>
        item.kind === 'deck_practice' && !isOwnHomework(item) ? item.deck_id : null,
      ),
    ),
  ]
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

  const start = async (assignment: Assignment, language?: string) => {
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
    setStarting(true);
    try {
      const session = await teaching.startAttempt(assignment.id);
      // The quiz screen picks the session up by id rather than creating one.
      navigate('quiz', { sessionId: session.id, assignmentId: assignment.id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setStarting(false);
    }
  };

  return { assignments, queued, error, setError, starting, decks: homeworkDecks, load, start, isOnline };
}

type CardsProps = {
  homework: ReturnType<typeof useHomework>;
  items: Assignment[];
  onDelete?: (assignment: Assignment) => void;
};

export function HomeworkCards({ homework, items, onDelete }: CardsProps) {
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isWide } = useResponsive();
  const { queued, starting, decks, start, isOnline } = homework;
  return (
    <TaskGrid wide={isWide}>
      {items.map((item) => {
        const own = isOwnHomework(item);
        return (
          <AssignmentCard
            key={item.id}
            style={isWide ? gridItem : undefined}
            assignment={item}
            isTeacher={own}
            queued={queued[item.id] ?? 0}
            unavailableReason={
              !own && item.kind === 'test' && testHomeworkClosed(item)
                ? t('homework.closedForAnswers')
                : !own && !isOnline && item.kind === 'test'
                  ? t('homework.testNeedsConnection')
                  : null
            }
            deck={item.deck_id ? decks[item.deck_id] : null}
            onStart={
              own ||
              starting ||
              (!isOnline && item.kind === 'test') ||
              (item.kind === 'test' && (testHomeworkClosed(item) || attemptsLeft(item.release) === 0))
                ? undefined
                : (chosen) => start(item, chosen)
            }
            // A test's papers are kept on the server; deck practice keeps none.
            // Offered once the test's rule lets them out.
            onResults={
              !own &&
              isOnline &&
              item.kind === 'test' &&
              item.my_submission &&
              item.release?.shown !== false
                ? () => navigate('results', { assignmentId: item.id })
                : undefined
            }
            onEdit={own ? () => navigate('homeworkEditor', { assignmentId: item.id }) : undefined}
            onDelete={own && onDelete ? () => onDelete(item) : undefined}
          />
        );
      })}
    </TaskGrid>
  );
}

/**
 * Homework: a student starts what has been set for them, a teacher sees what
 * they have set with each class's results folded into the card. A teacher who
 * joined a colleague's class has both.
 *
 * Offline-first for students: the list comes from the device straight away and
 * is refreshed when a sync brings a new copy. Deck homework is played on the
 * device and handed in by the next sync; a teacher's test needs a connection,
 * because its answer key never leaves the server.
 */
export default function HomeworkTab({ teacher, classroomId, status, onStatus }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const homework = useHomework();
  const { assignments, error, setError, load } = homework;
  const [notice, setNotice] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<Assignment | null>(null);
  const [busy, setBusy] = useState(false);

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusy(true);
    setError(null);
    try {
      await teaching.deleteAssignment(deleting.id);
      setNotice(t('tests.deleted', { title: deleting.title }));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setDeleting(null);
      setBusy(false);
    }
  };

  const inClass = (assignments ?? []).filter(
    (item) => classroomId === null || assignmentClasses(item).ids.includes(classroomId),
  );
  const shown = inClass.filter(
    (item) => status === 'all' || isAssignmentDone(item, isOwnHomework(item)) === (status === 'done'),
  );

  return (
    <>
      <StatusFilter
        selected={status}
        onSelect={onStatus}
        todoLabel={teacher ? t('homework.statusTodoTeacher') : t('homework.statusTodo')}
        doneLabel={teacher ? t('homework.statusDoneTeacher') : t('homework.statusDone')}
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {assignments === null ? (
        error ? null : <ActivityIndicator color={palette.primary} />
      ) : inClass.length === 0 ? (
        <Banner>{t('homework.none')}</Banner>
      ) : shown.length === 0 ? (
        <Banner>{t('homework.noneMatching')}</Banner>
      ) : (
        <HomeworkCards
          homework={homework}
          items={shown}
          onDelete={(item) => {
            setNotice(null);
            setDeleting(item);
          }}
        />
      )}

      <ConfirmDialog
        visible={deleting !== null}
        title={t('homework.deleteTitle')}
        message={t('homework.deleteConfirm', { title: deleting?.title ?? '' })}
        confirmLabel={busy ? t('common.loading') : t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={confirmDelete}
      />
    </>
  );
}
