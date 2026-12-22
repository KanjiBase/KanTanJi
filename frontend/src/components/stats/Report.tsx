import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { listDecks } from '../../api/decks';
import {
  fetchClassroomStats,
  fetchMyStats,
  fetchStudentStats,
  savedMyStats,
  type StatsWindow,
} from '../../api/stats';
import Banner from '../Banner';
import Card from '../Card';
import OptionRow from '../OptionRow';
import SearchSelect from '../SearchSelect';
import { longDay, percent } from './format';
import KanjiDetail from './KanjiDetail';
import KanjiGrid from './KanjiGrid';
import LessonBars from './LessonBars';
import Meter, { toneFor } from './Meter';
import MistakeList from './MistakeList';
import SeriesCharts from './SeriesCharts';
import StatTiles, { type Tile } from './StatTiles';
import StudentTable from './StudentTable';
import WordList from './WordList';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { getExercise } from '../../exercises/registry';
import { useI18n, type TranslationKey } from '../../i18n';
import { titleOf } from '../../lib/languages';
import { classDecks } from '../../lib/focus';
import { useNavigation } from '../../navigation/NavigationContext';
import { pending } from '../../offline/outbox';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta, KanjiStatus, StatsReport } from '../../types';

type Tab = 'overview' | 'kanji' | 'mistakes' | 'students' | 'lessons';

const WINDOWS: { value: StatsWindow; key: TranslationKey }[] = [
  { value: 7, key: 'stats.window7' },
  { value: 30, key: 'stats.window30' },
  { value: 90, key: 'stats.window90' },
  { value: 365, key: 'stats.window365' },
  { value: 0, key: 'stats.windowAll' },
];

/** What was answered: an exercise (its key, for one newer than this app) or a test. */
function modeName(mode: string, t: (key: TranslationKey) => string): string {
  if (mode === 'test') return t('stats.modeTest');
  const exercise = getExercise(mode);
  return exercise ? t(exercise.labelKey) : mode;
}

export type ReportFilter = { days: StatsWindow; deckId: string | null };

export const DEFAULT_FILTER: ReportFilter = { days: 30, deckId: null };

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
 * differ; a class adds the student table and the kanji to revisit in a lesson.
 */
export default function Report({ classroomId, studentId, focused = null, filter, onFilter, header }: Props) {
  const { days } = filter;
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
  const [tab, setTab] = useState<Tab>('overview');
  const [selected, setSelected] = useState<string | null>(null);
  /** The Kanji tab's groups folded away; kept here, so they stay folded across tabs and filters. */
  const [folded, setFolded] = useState<ReadonlySet<KanjiStatus>>(() => new Set());
  const [allWords, setAllWords] = useState(false);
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
  const offered = useMemo(() => (focused ? classDecks(decks ?? [], focused) : (decks ?? [])), [decks, focused]);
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

  useEffect(() => {
    if (deckId === undefined) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    const query = { days, deckId };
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
  }, [classroomId, studentId, focusedId, days, deckId, version, offlineCopy, t]);

  // A tab that no longer applies (lessons without a course) falls back.
  const tabs = useMemo(() => {
    const list: { value: Tab; label: string }[] = [
      { value: 'overview', label: t('stats.tabOverview') },
      { value: 'kanji', label: t('stats.tabKanji') },
      { value: 'mistakes', label: t('stats.tabMistakes') },
    ];
    if (isClass) list.push({ value: 'students', label: t('stats.tabStudents') });
    if (report?.lessons.length) list.push({ value: 'lessons', label: t('stats.tabLessons') });
    return list;
  }, [isClass, report, t]);
  const shownTab = tabs.some((item) => item.value === tab) ? tab : 'overview';

  const toggleGroup = (status: KanjiStatus) =>
    setFolded((current) => {
      const next = new Set(current);
      if (!next.delete(status)) next.add(status);
      return next;
    });

  const openKanji = (kanji: string) => {
    setSelected(kanji);
    setTab('kanji');
    // Its tile is highlighted in the grid: a folded group would hide it.
    const status = report?.kanji.find((item) => item.kanji === kanji)?.status;
    if (status && folded.has(status)) toggleGroup(status);
  };

  const everything = focused ? t('stats.allClassStudies') : t('stats.allDecks');
  const deckOptions = [
    { value: '', label: everything },
    ...offered.map((deck) => ({
      value: deck.id,
      label: titleOf(deck, meaningLanguage),
      hint: deck.lesson_count ? t('stats.deckLessons', { count: deck.lesson_count }) : undefined,
    })),
  ];

  return (
    <>
      {header?.(report)}

      <View style={styles.filters}>
        <View style={styles.filter}>
          <Text style={[styles.filterLabel, { color: palette.textMuted }]}>{t('stats.window')}</Text>
          <OptionRow<string>
            size="sm"
            selected={String(days)}
            onSelect={(value) => onFilter({ ...filter, days: Number(value) as StatsWindow })}
            choices={WINDOWS.map((item) => ({ value: String(item.value), label: t(item.key) }))}
          />
        </View>
        <View style={[styles.filter, styles.deckFilter]}>
          <SearchSelect
            label={t('stats.deck')}
            multiple={false}
            options={deckOptions}
            selected={[deckId ?? '']}
            onChange={(values) => onFilter({ ...filter, deckId: values[0] || null })}
            placeholder={everything}
            searchPlaceholder={t('stats.deckSearch')}
            noMatches={t('stats.deckNoMatches')}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('stats.deckHint')}</Text>
        </View>
      </View>

      {offlineCopy && savedAt !== null ? (
        <Banner>
          {savedAt > 0
            ? t('stats.offline', {
                date: new Date(savedAt).toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
                  dateStyle: 'medium',
                  timeStyle: 'short',
                }),
              })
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

      {!report && loading ? (
        <ActivityIndicator color={palette.primary} />
      ) : report ? (
        <>
          <OptionRow<Tab> selected={shownTab} onSelect={setTab} choices={tabs} />
          <View style={[styles.body, loading && styles.stale]}>
            {report.totals.answers === 0 ? (
              <Banner>{isClass ? t('stats.emptyClass') : isMine ? t('stats.emptyMine') : t('stats.emptyStudent')}</Banner>
            ) : null}

            {shownTab === 'overview' ? (
              <Overview report={report} isClass={isClass} onKanji={openKanji} onStudent={(id) =>
                classroomId && navigate('stats', { classroomId, studentId: id })
              } />
            ) : null}

            {shownTab === 'kanji' ? (
              <>
                <Card>
                  <View style={styles.block}>
                    <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.kanjiTitle')}</Text>
                    <Text style={[styles.hint, { color: palette.textMuted }]}>
                      {t('stats.kanjiHint', {
                        min: report.thresholds.min_answers,
                        weak: percent(report.thresholds.weak, language),
                        strong: percent(report.thresholds.strong, language),
                      })}
                    </Text>
                    {selected && report.kanji.some((item) => item.kanji === selected) ? (
                      <KanjiDetail report={report} kanji={selected} onClose={() => setSelected(null)} />
                    ) : null}
                    {report.kanji.length ? (
                      <KanjiGrid
                        kanji={report.kanji}
                        selected={selected}
                        onSelect={setSelected}
                        forClass={isClass}
                        collapsed={folded}
                        onToggle={toggleGroup}
                      />
                    ) : (
                      <Text style={[styles.hint, { color: palette.textMuted }]}>{t('stats.nothingYet')}</Text>
                    )}
                  </View>
                </Card>
                {report.words.length ? (
                  <Card>
                    <View style={styles.block}>
                      <View style={styles.titleRow}>
                        <Text style={[styles.sectionTitle, { color: palette.text }]}>
                          {allWords ? t('stats.wordsAll') : t('stats.wordsWeakest')}
                        </Text>
                        <Pressable accessibilityRole="button" onPress={() => setAllWords(!allWords)}>
                          <Text style={[styles.link, { color: palette.primary }]}>
                            {allWords ? t('stats.wordsShowWeakest') : t('stats.wordsShowAll')}
                          </Text>
                        </Pressable>
                      </View>
                      <WordList
                        thresholds={report.thresholds}
                        words={
                          allWords
                            ? report.words
                            : report.words
                                .filter(
                                  (word) =>
                                    word.answers >= report.thresholds.min_answers &&
                                    word.accuracy < report.thresholds.strong,
                                )
                                .slice(0, 15)
                        }
                      />
                    </View>
                  </Card>
                ) : null}
              </>
            ) : null}

            {shownTab === 'mistakes' ? (
              <Card>
                <View style={styles.block}>
                  <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.mistakesTitle')}</Text>
                  <Text style={[styles.hint, { color: palette.textMuted }]}>{t('stats.mistakesHint', { min: report.thresholds.min_repeats })}</Text>
                  <MistakeList
                    mistakes={report.mistakes}
                    confusions={report.confusions}
                    forClass={isClass}
                    minRepeats={report.thresholds.min_repeats}
                  />
                </View>
              </Card>
            ) : null}

            {shownTab === 'students' && report.students ? (
              <Card>
                <StudentTable
                  students={report.students}
                  thresholds={report.thresholds}
                  onOpen={(student) =>
                    classroomId && navigate('stats', { classroomId, studentId: student.student_id })
                  }
                />
              </Card>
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
        </>
      ) : null}
    </>
  );
}

/** The first tab: the headline numbers, activity over time, and what stands out. */
function Overview({
  report,
  isClass,
  onKanji,
  onStudent,
}: {
  report: StatsReport;
  isClass: boolean;
  onKanji: (kanji: string) => void;
  onStudent: (studentId: string) => void;
}) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { totals, thresholds } = report;

  const tiles: Tile[] = [
    { label: t('stats.answers'), value: String(totals.answers), hint: t('stats.sessionsCount', { count: totals.sessions }) },
    { label: t('stats.accuracy'), value: percent(totals.accuracy, language), hint: t('stats.accuracyHint') },
    isClass
      ? {
          label: t('stats.activeStudents'),
          value: `${(report.students ?? []).filter((s) => s.answers > 0).length} / ${report.subject.member_count ?? 0}`,
        }
      : {
          label: t('stats.streak'),
          value: String(totals.streak ?? 0),
          hint: t('stats.activeDaysCount', { count: totals.active_days }),
        },
    { label: t('stats.kanjiPractised'), value: String(totals.kanji), hint: t('stats.wordsCount', { count: totals.words }) },
  ];

  const weak = report.kanji.filter((item) => item.status === 'weak').slice(0, 16);
  const strong = report.kanji
    .filter((item) => item.status === 'strong')
    .sort((a, b) => b.answers - a.answers)
    .slice(0, 16);
  const attention = (report.students ?? []).filter((student) => student.flags.length > 0);

  const chips = (items: string[], tone: 'danger' | 'success') => (
    <View style={styles.chips}>
      {items.map((kanji) => (
        <Pressable
          key={kanji}
          accessibilityRole="button"
          onPress={() => onKanji(kanji)}
          style={({ hovered }: any) => [
            styles.kanjiChip,
            {
              backgroundColor: tone === 'danger' ? palette.dangerSoft : palette.successSoft,
              borderColor: hovered ? palette.textMuted : 'transparent',
            },
          ]}
        >
          <Text style={[styles.kanjiChipText, { color: palette.text }]}>{kanji}</Text>
        </Pressable>
      ))}
    </View>
  );

  return (
    <>
      <StatTiles tiles={tiles} />

      {isClass && report.revisit?.length ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.revisitTitle')}</Text>
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t('stats.revisitHint', {
                share: percent(thresholds.revisit_share, language),
                min: thresholds.min_student_answers,
                weak: percent(thresholds.weak, language),
              })}
            </Text>
            {chips(report.revisit.slice(0, 24), 'danger')}
          </View>
        </Card>
      ) : null}

      {isClass && attention.length ? (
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
                        { days: thresholds.inactive_days },
                      ),
                    )
                    .join(' · ')}
                </Text>
              </Pressable>
            ))}
          </View>
        </Card>
      ) : null}

      <Card>
        <SeriesCharts series={report.series} bucket={report.bucket} />
      </Card>

      {!isClass && (weak.length || strong.length) ? (
        <Card>
          <View style={styles.block}>
            {weak.length ? (
              <>
                <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.needsWork')}</Text>
                {chips(weak.map((item) => item.kanji), 'danger')}
              </>
            ) : null}
            {strong.length ? (
              <>
                <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.goingWell')}</Text>
                {chips(strong.map((item) => item.kanji), 'success')}
              </>
            ) : null}
          </View>
        </Card>
      ) : null}

      {report.modes.length ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('stats.byExercise')}</Text>
            {report.modes.map((mode) => (
              <View key={mode.mode} style={styles.modeRow}>
                <View style={styles.modeHead}>
                  <Text style={[styles.modeName, { color: palette.text }]}>
                    {modeName(mode.mode, t)}
                  </Text>
                  <Text style={[styles.modeValue, { color: palette.text }]}>
                    {percent(mode.accuracy, language)}{' '}
                    <Text style={{ color: palette.textMuted }}>· {t('stats.answersCount', { count: mode.answers })}</Text>
                  </Text>
                </View>
                <Meter value={mode.accuracy} tone={toneFor(mode.accuracy, thresholds)} />
              </View>
            ))}
          </View>
        </Card>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  filters: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.lg, alignItems: 'flex-start' },
  // Shrinks to the screen, so the period chips wrap instead of running off it.
  filter: { gap: spacing.xs, flexShrink: 1, maxWidth: '100%' },
  deckFilter: { flexGrow: 1, flexBasis: 260, maxWidth: 420 },
  filterLabel: { fontSize: 12, fontWeight: '700' },
  hint: { fontSize: 13, lineHeight: 19 },
  body: { gap: spacing.xl },
  stale: { opacity: 0.6 },
  block: { gap: spacing.md },
  sectionTitle: { fontSize: 17, fontWeight: '700' },
  titleRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', gap: spacing.md },
  link: { fontSize: 13, fontWeight: '700' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  kanjiChip: {
    minWidth: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radius.md,
    borderWidth: 2,
  },
  kanjiChipText: { fontSize: 24, fontWeight: '600' },
  attentionRow: { gap: 2 },
  attentionName: { fontSize: 15, fontWeight: '700' },
  modeRow: { gap: 4 },
  modeHead: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md, flexWrap: 'wrap' },
  modeName: { fontSize: 15, fontWeight: '600' },
  modeValue: { fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
