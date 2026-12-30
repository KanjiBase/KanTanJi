import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { listDecks } from '../../api/decks';
import { fetchClassroomStats, fetchMyStats, fetchStudentStats, savedMyStats } from '../../api/stats';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { useI18n } from '../../i18n';
import { usePreference } from '../../hooks/usePreference';
import { classDecks } from '../../lib/focus';
import { titleOf } from '../../lib/languages';
import { isNarrowed, type ReportFilter } from '../../lib/statsFilter';
import { useNavigation } from '../../navigation/NavigationContext';
import { pending } from '../../offline/outbox';
import { spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta, StatsReport } from '../../types';
import Banner from '../Banner';
import Card from '../Card';
import Tabs from '../Tabs';
import ActivityTab from './ActivityTab';
import LessonBars from './LessonBars';
import ProblemsTab from './ProblemsTab';
import ReportFilters from './ReportFilters';
import ScheduleTab from './ScheduleTab';
import StudentTable from './StudentTable';

type Tab = 'problems' | 'schedule' | 'activity' | 'students' | 'lessons';

type Props = {
  /** A class, for its teacher. With `studentId`: one student of it. Neither: your own. */
  classroomId?: string;
  studentId?: string;
  /** Your own: the class being studied for, whose studies it is limited to. */
  focused?: Classroom | null;
  filter: ReportFilter;
  onFilter: (filter: ReportFilter) => void;
  /** The page's title, which may name who the report turned out to be about. */
  header?: (report: StatsReport | null) => React.ReactNode;
};

/**
 * One report, for three readers: a learner's own, a teacher's view of a class,
 * and of one student in it. The questions are the same and only whose answers
 * differ. The learner alone sees their schedule and can practise what is
 * listed; a class adds the student table and the kanji to revisit in a lesson.
 */
export default function Report({ classroomId, studentId, focused = null, filter, onFilter, header }: Props) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();
  const { navigate } = useNavigation();
  const { version } = useSync();
  const { isOnline } = useNetwork();

  //-- The decks to filter by; null until they are known.
  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [report, setReport] = useState<StatsReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<Tab>('problems');
  const [waiting, setWaiting] = useState(0);
  /** Offline: when the copy shown was saved, or 0 when this view was never saved. */
  const [savedAt, setSavedAt] = useState<number | null>(null);

  const isClass = Boolean(classroomId && !studentId);
  const isMine = !classroomId;
  const offlineCopy = isMine && !isOnline;

  useEffect(() => {
    const controller = new AbortController();
    listDecks(controller.signal)
      .then((list) => setDecks(list.filter((deck) => deck.kanji_count > 0)))
      .catch(() => {
        if (!controller.signal.aborted) setDecks([]);
      });
    return () => controller.abort();
  }, []);
  const [own] = usePreference(focused ? (`classDecks:${focused.id}` as const) : null);
  const offered = useMemo(() => (focused ? classDecks(decks ?? [], focused, own) : (decks ?? [])), [decks, focused, own]);
  // A remembered deck may be gone since: then it filters nothing. Undefined
  // while there is one and the list has yet to say.
  const deckId =
    filter.deckId === null
      ? null
      : decks === null
        ? undefined
        : offered.some((deck) => deck.id === filter.deckId)
          ? filter.deckId
          : null;
  const focusedId = focused?.id ?? null;

  // My progress counts only what the server has: say how much is still queued.
  useEffect(() => {
    if (!isMine) return;
    let cancelled = false;
    pending().then((queue) => {
      if (!cancelled) setWaiting(queue.filter((op) => op.kind === 'practice.finished').length);
    });
    return () => {
      cancelled = true;
    };
  }, [isMine, version]);

  const { days, mode, skill, source } = filter;
  // Lessons are the deck's, and tags its or the class's: without one they filter nothing.
  const lesson = deckId ? filter.lesson : null;
  const tagKey = JSON.stringify(deckId || focusedId ? filter.tags : []);
  const narrowed = isNarrowed({ lesson, mode, skill, source, tags: JSON.parse(tagKey) as string[] });

  useEffect(() => {
    if (deckId === undefined) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    const query = { days, deckId, lesson, mode, skill, source, tags: JSON.parse(tagKey) as string[] };
    const mine = { ...query, classroomId: focusedId };

    // Offline, your own progress is the copy on the device. Read directly
    // rather than tried online first, so pinning the app offline shows exactly
    // what a phone without a signal would.
    if (offlineCopy) {
      void savedMyStats(mine).then((saved) => {
        if (controller.signal.aborted) return;
        // A view never saved shows nothing, rather than another period's numbers.
        setReport(saved?.report ?? null);
        setSavedAt(saved?.savedAt ?? 0);
        setLoading(false);
      });
      return () => controller.abort();
    }
    setSavedAt(null);

    const request = classroomId
      ? studentId
        ? fetchStudentStats(classroomId, studentId, query, controller.signal)
        : fetchClassroomStats(classroomId, query, controller.signal)
      : fetchMyStats(mine, controller.signal);
    request
      .then((result) => {
        if (controller.signal.aborted) return;
        setReport(result);
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
        setLoading(false);
      });
    return () => controller.abort();
  }, [classroomId, studentId, focusedId, days, deckId, lesson, mode, skill, source, tagKey, version, offlineCopy, t]);

  // A tab that no longer applies (lessons without a course) falls back.
  const tabs: { value: Tab; label: string }[] = [
    { value: 'problems', label: t('stats.tabProblems') },
    ...(isMine ? [{ value: 'schedule' as const, label: t('stats.tabSchedule') }] : []),
    { value: 'activity', label: t('stats.tabActivity') },
    ...(isClass ? [{ value: 'students' as const, label: t('stats.tabStudents') }] : []),
    ...(report?.lessons.length ? [{ value: 'lessons' as const, label: t('stats.tabLessons') }] : []),
  ];
  const shownTab = tabs.some((item) => item.value === tab) ? tab : 'problems';
  const openStudent = (id: string) => classroomId && navigate('stats', { classroomId, studentId: id });

  return (
    <>
      {header?.(report)}

      <ReportFilters
        filter={filter}
        onFilter={onFilter}
        deckId={deckId ?? null}
        offered={offered}
        everything={focused ? t('stats.allClassStudies') : t('stats.allDecks')}
        tagged={focused ? offered.map((deck) => deck.id) : []}
      />

      {offlineCopy && savedAt !== null ? (
        <Banner>
          {savedAt > 0
            ? t('stats.offline', {
                date: new Date(savedAt).toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
                  dateStyle: 'medium',
                  timeStyle: 'short',
                }),
              })
            : narrowed
              ? t('stats.filtersOnline')
              : deckId
                ? t('stats.notSavedDeck')
                : t('stats.notSaved')}
        </Banner>
      ) : null}
      {isMine && waiting > 0 ? <Banner>{t('stats.waitingSync', { count: waiting })}</Banner> : null}
      {report?.scope.classroom_id && !report.scope.studies?.length ? (
        <Banner>{t('stats.classStudiesNothing')}</Banner>
      ) : null}
      {isClass ? <Banner>{t('stats.classPrivacy')}</Banner> : null}
      {error ? <Banner tone="error">{error}</Banner> : null}

      {report || isMine ? <Tabs<Tab> selected={shownTab} onSelect={setTab} tabs={tabs} /> : null}
      {shownTab === 'schedule' ? (
        <ScheduleTab deckId={deckId ?? null} />
      ) : !report ? (
        loading ? <ActivityIndicator color={palette.primary} /> : null
      ) : (
        <View style={[styles.body, loading && styles.stale]}>
          {report.totals.answers === 0 ? (
            <Banner>
              {t(narrowed ? 'stats.emptyFiltered' : isClass ? 'stats.emptyClass' : isMine ? 'stats.emptyMine' : 'stats.emptyStudent')}
            </Banner>
          ) : null}

          {shownTab === 'problems' ? (
            <ProblemsTab report={report} kind={filter.kind} isClass={isClass} isMine={isMine} />
          ) : null}
          {shownTab === 'activity' ? <ActivityTab report={report} isClass={isClass} /> : null}

          {shownTab === 'students' && report.students ? (
            <>
              <Attention report={report} onStudent={openStudent} />
              <Card>
                <StudentTable
                  students={report.students}
                  thresholds={report.thresholds}
                  onOpen={(student) => openStudent(student.student_id)}
                />
              </Card>
            </>
          ) : null}

          {shownTab === 'lessons' ? (
            <Card>
              <View style={styles.block}>
                <Text style={[styles.sectionTitle, { color: palette.text }]}>
                  {t('stats.lessonsTitle', {
                    deck: titleOf(
                      report.scope.studies?.[0] ?? {
                        title: report.scope.deck_title ?? '',
                        titles: report.scope.deck_titles,
                      },
                      meaningLanguage,
                    ),
                  })}
                </Text>
                <LessonBars lessons={report.lessons} thresholds={report.thresholds} />
              </View>
            </Card>
          ) : null}
        </View>
      )}
    </>
  );
}

/** The students of a class who might need help, and why. */
function Attention({ report, onStudent }: { report: StatsReport; onStudent: (studentId: string) => void }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const attention = (report.students ?? []).filter((student) => student.flags.length > 0);
  if (attention.length === 0) return null;
  return (
    <Card>
      <View style={styles.block}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.attentionTitle')}</Text>
        {attention.map((student) => (
          <Pressable
            key={student.student_id}
            accessibilityRole="link"
            onPress={() => onStudent(student.student_id)}
            style={styles.attentionRow}
          >
            <Text style={[styles.attentionName, { color: palette.primary }]}>{student.display_name}</Text>
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {student.flags
                .map((flag) =>
                  t(
                    flag === 'inactive'
                      ? 'stats.flagInactive'
                      : flag === 'low'
                        ? 'stats.flagLow'
                        : 'stats.flagDropping',
                    { days: report.thresholds.inactive_days },
                  ),
                )
                .join(' · ')}
            </Text>
          </Pressable>
        ))}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  hint: { fontSize: 13, lineHeight: 19 },
  body: { gap: spacing.xl },
  stale: { opacity: 0.6 },
  block: { gap: spacing.md },
  sectionTitle: { fontSize: 17, fontWeight: '700' },
  attentionRow: { gap: 2 },
  attentionName: { fontSize: 15, fontWeight: '700' },
});
