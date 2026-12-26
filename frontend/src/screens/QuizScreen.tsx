import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import AboutWordCard from '../components/AboutWordCard';
import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import KanjiBaseLink from '../components/KanjiBaseLink';
import ProgressBar from '../components/ProgressBar';
import RateCard from '../components/RateCard';
import { releaseNote } from '../components/TestCards';
import StarButton from '../components/StarButton';
import TestReview from '../components/TestReview';
import Screen from '../components/Screen';
import { chestName } from '../api/garden';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import type { ExerciseOptions } from '../exercises/base';
import { viewOf } from '../exercises/components';
import { DEFAULT_MODE, getGraded } from '../exercises/registry';
import TestQuestion from '../exercises/shared/TestQuestion';
import { useMaterials } from '../hooks/useMaterials';
import { useQuizSession } from '../hooks/useQuizSession';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { kanjibaseWordUrl } from '../lib/kanjibase';
import type { PracticeSet } from '../lib/practiceSet';
import type { PracticeSetup } from '../lib/preferences';
import { formatScore } from '../lib/score';
import { earnsPracticeChest } from '../offline/garden';
import type { WordChoice } from '../offline/generators';
import { multiplierFor, payoutRules } from '../offline/payout';
import { Sheet } from '../steps/materials';
import { radius, spacing, useTheme } from '../theme';

/** A combo multiplier as shown: "1.5", "2". */
function formatMultiplier(multiplier: number): string {
  return String(Math.round(multiplier * 10) / 10);
}

type Props = {
  deckId?: string;
  mode?: string;
  /** A set the app picks instead of a deck, and for `items` which. */
  set?: PracticeSet;
  size?: number;
  items?: string[];
  plan?: PracticeSetup;
  /** Set when the server created the session — a teacher's test. */
  sessionId?: string;
  /** Deck homework: played here, filed with the teacher when it syncs. */
  assignmentId?: string;
  /** The part of the homework. */
  stepId?: string;
  questionCount?: number;
  lessonKeys?: string[];
  maxLevel?: number;
  labels?: string[];
  /** Which words besides, as a step of a class chooses them. */
  words?: WordChoice;
  /** The exercise's switches that are on. */
  options?: ExerciseOptions;
  /** The language meanings are shown in (missing = the one chosen in Settings). */
  meaningLanguage?: string;
};

export default function QuizScreen({
  deckId,
  mode = DEFAULT_MODE,
  set,
  size,
  items,
  plan,
  sessionId,
  assignmentId,
  stepId,
  questionCount,
  lessonKeys,
  maxLevel,
  labels,
  words,
  options,
  meaningLanguage,
}: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const { isWide, isCompact } = useResponsive();
  const { isAuthenticated } = useAuth();
  const { status: syncStatus, pendingCount, autoAllowed } = useSync();
  //-- The streak towards the next chest, this practice included once queued.
  const { streak, rules: gardenRules } = useGarden();
  const { isOnline } = useNetwork();
  const [showRuby, setShowRuby] = useState(true);
  //-- Meaning -> word: furigana on the word options. Off by default, since
  //-- reading the kanji is the point; kept from question to question.
  const [choiceRubyPreference, setChoiceRubyPreference] = useState(false);
  //-- Once a question is answered its options show furigana anyway; toggling
  //-- then changes only that question, not the preference.
  const [choiceRubyOverride, setChoiceRubyOverride] = useState<{
    questionId: string;
    show: boolean;
  } | null>(null);

  const quiz = useQuizSession({
    deckId,
    mode,
    set,
    size,
    items,
    plan,
    sessionId,
    assignmentId,
    stepId,
    questionCount,
    lessonKeys,
    maxLevel,
    labels,
    words,
    options,
    meaningLanguage,
  });
  const isHomework = Boolean(assignmentId ?? quiz.session?.assignment_id);
  const materials = useMaterials();
  const [sheetsHidden, setSheetsHidden] = useState(false);
  const [confirmingSubmit, setConfirmingSubmit] = useState(false);
  //-- The streak as it was before this practice was queued, so the results
  //-- can say what this one did rather than what the day already had.
  const streakBefore = useRef(streak);
  useEffect(() => {
    if (!quiz.isQueued) streakBefore.current = streak;
  }, [streak, quiz.isQueued]);

  // Space moves on once a question is answered — the same as pressing "Next
  // question" (or "See results" after the last one). Web only: a phone has no
  // keyboard to press it on.
  const canAdvance =
    quiz.status === 'ready' && !quiz.isFinished && !quiz.isTest && quiz.result !== null;
  const advance = useRef(quiz.next);
  advance.current = quiz.next;
  useEffect(() => {
    if (Platform.OS !== 'web' || !canAdvance || typeof window === 'undefined') return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.code !== 'Space' && event.key !== ' ') return;
      const target = event.target as HTMLElement | null;
      // Typing a space is still typing.
      if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) {
        return;
      }
      // Caught before any button sees it, so a focused button cannot act on
      // the same press, and the page does not scroll.
      event.preventDefault();
      event.stopPropagation();
      // Holding the key down must not race through the questions.
      if (!event.repeat) advance.current();
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [canAdvance]);

  if (quiz.status === 'loading') {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={palette.primary} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('quiz.preparing')}</Text>
        </View>
      </Screen>
    );
  }

  if (quiz.status === 'error' || (!quiz.question && !quiz.card && !quiz.isFinished)) {
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.errorBody}>
            <Text style={[styles.heading, { color: palette.text }]}>
              {t('quiz.couldNotStart')}
            </Text>
            <Banner tone="error">{quiz.error ?? t('common.unknownError')}</Banner>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {t('quiz.checkBackend')}
            </Text>
            <View style={styles.rowActions}>
              <Button label={t('common.retry')} onPress={quiz.restart} />
              {/* Usually the deck is the problem — offline it may not be saved —
                  so the deck list is a more useful escape than the home page. */}
              <Button
                label={t('home.openPractice')}
                variant="secondary"
                onPress={() => navigate('decks')}
              />
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  if (quiz.isFinished) {
    const max = quiz.maxScore || quiz.total;
    const percentage = Math.round((quiz.score / max) * 100);
    const submission = quiz.submission;
    const synced = pendingCount === 0 && syncStatus !== 'syncing';
    //-- The chest every practice that counts gives; the server gives it when
    //-- this practice syncs, by the same rule.
    const practiceChest = isAuthenticated && quiz.isQueued && !quiz.isTest ? gardenRules.practice_chest : null;
    const earnedChest = practiceChest ? earnsPracticeChest(quiz.score, max, gardenRules) : false;
    //-- A handed-in test: the paper follows the score on the same page, and
    //-- the results page shows it again later. A test may hold it back (until
    //-- it closes, or the last attempt): then this says when it will come.
    const paper = quiz.isTest ? quiz.review : [];
    const waiting = quiz.isTest ? releaseNote(quiz.release, t, language) : null;
    return (
      <Screen centerContent={paper.length === 0}>
        <Card>
          <View style={styles.resultBody}>
            <Text style={[styles.eyebrow, { color: palette.primary }]}>{t('quiz.finished')}</Text>
            {/* Stopped after cards alone, nothing was scored. */}
            {quiz.maxScore > 0 ? (
              <>
                <Text style={[styles.score, { color: palette.text }]}>
                  {formatScore(quiz.score)} / {formatScore(max)}
                </Text>
                <Text style={[styles.muted, { color: palette.textMuted }]}>
                  {t('quiz.percentCorrect', { percent: percentage })}
                  {percentage >= 80
                    ? t('quiz.praiseHigh')
                    : percentage >= 50
                      ? t('quiz.praiseMid')
                      : t('quiz.praiseLow')}
                </Text>
                <ProgressBar value={quiz.score} total={max} />
              </>
            ) : null}
            {quiz.cardsDone ? (
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('quiz.cardsToo', { count: quiz.cardsDone.count })}</Text>
            ) : null}

            {/* A test is filed by the server as it is handed in; deck homework
                is filed when its queued session syncs. */}
            {submission ? (
              <Banner tone={submission.passed ? 'success' : 'error'}>
                {t('quiz.handedIn', {
                  score: formatScore(submission.best_score),
                  max: formatScore(submission.max_score),
                  status: submission.passed ? t('quiz.passed') : t('quiz.notPassed'),
                })}
              </Banner>
            ) : null}

            {isAuthenticated ? (
              <View style={styles.reward}>
                {/* Never negative: mistakes cost only what the session earned. */}
                <Text style={[styles.muted, { color: palette.textMuted }]}>
                  {t('quiz.bambooEarned')}
                </Text>
                <BambooBadge amount={quiz.bambooEarned} size="large" signed />
                {/* Practice only: a test pays flat, from the paper's total. */}
                {!quiz.isTest && (quiz.bestCombo > 0 || quiz.lostToMistakes > 0) ? (
                  <Text style={[styles.muted, { color: palette.textMuted }]}>
                    {[
                      quiz.bestCombo > 0 ? t('quiz.bestCombo', { count: quiz.bestCombo }) : '',
                      quiz.lostToMistakes > 0
                        ? t('quiz.lostToMistakes', { amount: quiz.lostToMistakes })
                        : '',
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </Text>
                ) : null}
              </View>
            ) : (
              <Banner>{t('quiz.signInForBamboo')}</Banner>
            )}

            {/* What it did for the streak. Only practice counts, not a test. */}
            {isAuthenticated && quiz.isQueued && !quiz.isTest ? (
              <Banner
                tone={streak.todayComplete && !streakBefore.current.todayComplete ? 'success' : 'info'}
              >
                {max < gardenRules.streak_min_questions
                  ? t('streak.resultTooShort', { count: gardenRules.streak_min_questions })
                  : streak.todayComplete && streakBefore.current.todayComplete
                    ? t('streak.resultAlreadyDone', {
                        filled: streak.filled,
                        days: gardenRules.streak_days,
                      })
                    : streak.todayComplete
                      ? streak.filled === gardenRules.streak_days
                        ? t('streak.resultWeekDone')
                        : t('streak.resultTodayDone', {
                            filled: streak.filled,
                            days: gardenRules.streak_days,
                          })
                      : t('streak.resultMore', {
                        count: Math.max(1, gardenRules.streak_half_sessions - streak.todayQualifying),
                      })}
              </Banner>
            ) : null}

            {practiceChest ? (
              <Banner tone={earnedChest ? 'success' : 'info'}>
                {earnedChest
                  ? synced
                    ? t('quiz.chestEarned', { name: chestName(practiceChest, language) })
                    : t('quiz.chestEarnedQueued', { name: chestName(practiceChest, language) })
                  : t('quiz.chestHint', {
                      name: chestName(practiceChest, language),
                      count: gardenRules.streak_min_questions,
                      percent: Math.round(practiceChest.min_ratio * 100),
                    })}
              </Banner>
            ) : null}

            {/* Where the result is now. It counts once the server has it, and
                saying so is what makes offline practice trustworthy. */}
            {quiz.isQueued ? (
              <Banner tone={synced ? 'success' : 'info'}>
                {synced
                  ? isHomework
                    ? t('sync.homeworkSynced')
                    : t('sync.resultSynced')
                  : !isOnline
                    ? isHomework
                      ? t('sync.homeworkQueuedOffline')
                      : t('sync.resultQueuedOffline')
                    : autoAllowed
                      ? t('sync.resultSyncing')
                      : t('sync.resultQueuedManual')}
              </Banner>
            ) : null}

            <View style={styles.rowActions}>
              {/* A handed-in paper offers no "again": the session is spent, and
                  the server refuses a second submission anyway. */}
              {isHomework || quiz.isTest ? (
                <Button label={t('nav.homework')} onPress={() => navigate('classes', { tab: 'work' })} />
              ) : (
                <Button label={t('quiz.practiseAgain')} onPress={quiz.restart} />
              )}
              {/* Where the chest it earned is opened: with the cards, if it drops any. */}
              {practiceChest && earnedChest ? (
                <Button
                  label={t('quiz.openChest')}
                  variant="secondary"
                  onPress={() => navigate(practiceChest.drops?.cards ? 'cards' : 'garden')}
                />
              ) : null}
              {isAuthenticated ? (
                <Button
                  label={t('quiz.goToGarden')}
                  variant="secondary"
                  onPress={() => navigate('garden')}
                />
              ) : null}
              {/* Back to the deck list rather than the home page: the obvious
                  next move after finishing is to pick the next thing. */}
              <Button
                label={t('home.openPractice')}
                variant="secondary"
                onPress={() => navigate('decks')}
              />
            </View>
          </View>
        </Card>
        {waiting ? <Banner>{waiting}</Banner> : null}
        {paper.length > 0 ? (
          <View style={styles.paper}>
            <Text style={[styles.paperTitle, { color: palette.text }]}>{t('results.listTitle')}</Text>
            <TestReview questions={paper} />
          </View>
        ) : null}
      </Screen>
    );
  }

  /** Ends practice early, keeping what was answered. Homework and tests are whole. */
  const stopButton =
    isHomework || quiz.isTest ? null : (
      <Button
        size="sm"
        variant="ghost"
        label={t('review.stop')}
        onPress={() => (quiz.canStop ? void quiz.stop() : navigate('decks'))}
      />
    );

  if (quiz.card) {
    return (
      <Screen>
        <View style={styles.progressBlock}>
          <View style={styles.progressHeader}>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {t('quiz.questionOf', { current: quiz.questionNumber, total: quiz.total })}
            </Text>
            {stopButton}
          </View>
          <ProgressBar value={quiz.questionNumber - 1} total={quiz.total} />
        </View>
        <RateCard key={quiz.questionNumber} card={quiz.card} onRate={quiz.rateCard} />
      </Screen>
    );
  }

  const { result, isTest } = quiz;
  const question = quiz.question!;
  const answered = result !== null;
  const askedName =
    question.prompt.surface ||
    result?.answer_word?.surface ||
    question.options.find((option) => option.id === result?.correct_option_id)?.text ||
    '';
  const exercise = isTest ? undefined : getGraded(question.mode ?? quiz.session!.mode);
  const view = exercise ? viewOf(exercise.key) : undefined;
  const Question = view?.Question ?? TestQuestion;
  // Whose furigana can be toggled: the options' when the prompt is a meaning.
  const furigana = exercise ? exercise.furigana : question.answer_type === 'text' ? null : 'prompt';
  const onOptions = furigana === 'options';
  const showChoiceRuby =
    choiceRubyOverride?.questionId === question.id
      ? choiceRubyOverride.show
      : answered || choiceRubyPreference;

  // On a phone the toggle is the whole screen: a tap anywhere that is not a
  // button shows or hides the furigana. Buttons (the answers, Next) still take
  // their own taps — the innermost pressable wins. Only where furigana exists:
  // a reading exercise hides it on purpose.
  // A word written in kana has no furigana, and neither may all the options.
  const hasFurigana =
    furigana === null
      ? false
      : onOptions
        ? question.options.some((option) => option.segments?.some((segment) => segment.ruby))
        : question.prompt.segments.some((segment) => segment.ruby);
  const tapAnywhere = (isCompact || Platform.OS !== 'web') && hasFurigana;
  const toggleRuby = onOptions
    ? () =>
        answered
          ? setChoiceRubyOverride({ questionId: question.id, show: !showChoiceRuby })
          : setChoiceRubyPreference(!showChoiceRuby)
    : () => setShowRuby((current) => !current);
  const rubyShown = onOptions ? showChoiceRuby : showRuby;
  const toggleLabel = onOptions
    ? tapAnywhere
      ? rubyShown
        ? t('quiz.tapToHideChoiceFurigana')
        : t('quiz.tapToShowChoiceFurigana')
      : rubyShown
        ? t('quiz.hideChoiceFurigana')
        : t('quiz.showChoiceFurigana')
    : tapAnywhere
      ? rubyShown
        ? t('quiz.tapToHideFurigana')
        : t('quiz.tapToShowFurigana')
      : rubyShown
        ? t('quiz.hideFurigana')
        : t('quiz.showFurigana');

  // The combo, from two right answers in a row — signed-in practice only, as
  // it is about bamboo. While a mistake that broke one is on screen, that
  // instead; the next answer clears it.
  const latestResult = quiz.result;
  const comboBroken = Boolean(latestResult?.combo_broken) && !isTest;
  const comboShown = isAuthenticated && !isTest && quiz.combo >= 2;
  const comboMultiplier = comboShown
    ? multiplierFor(quiz.combo, payoutRules(gardenRules))
    : 1;
  const comboPill = !isAuthenticated ? null : comboBroken ? (
    <View
      accessibilityLiveRegion="polite"
      style={[styles.comboPill, { backgroundColor: palette.dangerSoft, borderColor: palette.danger }]}
    >
      <Text style={[styles.comboText, { color: palette.danger }]}>{t('quiz.comboLost')}</Text>
    </View>
  ) : comboShown ? (
    <View
      accessibilityLiveRegion="polite"
      style={[styles.comboPill, { backgroundColor: palette.warningSoft, borderColor: palette.warning }]}
    >
      <Text style={[styles.comboText, { color: palette.warning }]}>
        {comboMultiplier > 1
          ? t('quiz.comboWithMultiplier', { count: quiz.combo, multiplier: formatMultiplier(comboMultiplier) })
          : t('quiz.combo', { count: quiz.combo })}
      </Text>
    </View>
  ) : null;

  const section = isTest
    ? [...(quiz.session!.sections ?? [])].reverse().find((one) => one.start < quiz.questionNumber)
    : undefined;
  const sheets = section?.materials ?? [];

  const page = (
    <>
      <View style={styles.progressBlock}>
        <View style={styles.progressHeader}>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('quiz.questionOf', { current: quiz.questionNumber, total: quiz.total })}
          </Text>
          {comboPill}
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('quiz.pointsScored', { score: formatScore(quiz.score) })}
          </Text>
          {stopButton}
        </View>
        <ProgressBar value={quiz.questionNumber - 1} total={quiz.total} />
      </View>

      {section && (section.title || sheets.length > 0) ? (
        <View style={styles.section}>
          {section.title ? <Text style={[styles.sectionTitle, { color: palette.text }]}>{section.title}</Text> : null}
          {sheets.length > 0 ? (
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ expanded: !sheetsHidden }}
              onPress={() => setSheetsHidden((hidden) => !hidden)}
            >
              <Text style={[styles.toggle, { color: palette.primary }]}>
                {t(sheetsHidden ? 'quiz.showMaterials' : 'quiz.hideMaterials')}
              </Text>
            </Pressable>
          ) : null}
          {sheetsHidden ? null : sheets.map((step) => <Sheet key={step.id} step={step} openFile={materials.openFile} />)}
          {materials.error ? <Banner tone="error">{materials.error}</Banner> : null}
        </View>
      ) : null}

      <Question
        question={question}
        result={result}
        options={plan?.options ?? options ?? {}}
        submitting={quiz.isSubmitting}
        rubyShown={rubyShown}
        rubyToggle={
          hasFurigana ? (
            <Pressable onPress={toggleRuby} accessibilityRole="button">
              <Text style={[styles.toggle, { color: palette.primary }]}>{toggleLabel}</Text>
            </Pressable>
          ) : null
        }
        onAnswer={isTest ? (input) => quiz.draftAnswer(question.id, input) : quiz.answer}
        test={isTest ? { draft: quiz.draft[question.id] } : undefined}
      />

      {/* Sitting a test: move between questions freely, hand in at the end. */}
      {isTest && !answered ? (
        <View style={styles.testNav}>
          <Button
            label={t('quiz.previous')}
            variant="secondary"
            onPress={() => quiz.goTo(quiz.questionNumber - 2)}
            disabled={!quiz.canGoBack || quiz.isSubmitting}
          />
          <Text style={[styles.answeredCount, { color: palette.textMuted }]}>
            {t('quiz.answeredCount', {
              count: Object.keys(quiz.draft).length,
              total: quiz.total,
            })}
          </Text>
          {quiz.isLastQuestion ? (
            <Button
              label={t('quiz.handIn')}
              onPress={() => setConfirmingSubmit(true)}
              loading={quiz.isSubmitting}
            />
          ) : (
            <Button
              label={t('quiz.nextQuestion')}
              onPress={quiz.next}
              disabled={quiz.isSubmitting}
            />
          )}
        </View>
      ) : null}

      {answered ? (
        <View style={styles.feedback}>
          {view ? <view.Feedback question={question} result={result} /> : null}

          {/* Only a session played on the device has it: never a teacher's test. */}
          {result.about ? <AboutWordCard about={result.about} /> : null}

          {result.bamboo_awarded !== 0 || result.item ? (
            <View style={styles.afterAnswer}>
              {result.bamboo_awarded !== 0 ? (
                <View style={styles.rewardInline}>
                  <BambooBadge amount={result.bamboo_awarded} signed />
                  {result.bamboo_awarded > 0 && (result.multiplier ?? 1) > 1 ? (
                    <Text style={[styles.multiplier, { color: palette.warning }]}>
                      {`×${formatMultiplier(result.multiplier ?? 1)}`}
                    </Text>
                  ) : null}
                </View>
              ) : null}
              {/* A word from KanjiBase: its record there, to look at or correct. */}
              {result.item || result.kb_entity_id ? (
                <View style={styles.afterAnswerSide}>
                  {result.item ? <StarButton item={result.item} name={askedName} /> : null}
                  {result.kb_entity_id ? (
                    <KanjiBaseLink
                      url={kanjibaseWordUrl(result.kb_entity_id)}
                      label={t('kanjibase.open', { name: askedName })}
                    />
                  ) : null}
                </View>
              ) : null}
            </View>
          ) : null}

          <Button
            label={quiz.isLastQuestion ? t('quiz.seeResults') : t('quiz.nextQuestion')}
            onPress={quiz.next}
            fullWidth={!isWide}
          />
          {Platform.OS === 'web' && !isCompact ? (
            <Text style={[styles.keyHint, { color: palette.textMuted }]}>
              {t('quiz.spaceHint')}
            </Text>
          ) : null}
        </View>
      ) : null}

      {quiz.error ? <Banner tone="error">{quiz.error}</Banner> : null}

      <ConfirmDialog
        visible={confirmingSubmit}
        title={t('quiz.handInTitle')}
        message={t('quiz.handInConfirm', {
          answered: Object.keys(quiz.draft).length,
          total: quiz.total,
        })}
        confirmLabel={t('quiz.handIn')}
        onCancel={() => setConfirmingSubmit(false)}
        onConfirm={() => {
          setConfirmingSubmit(false);
          void quiz.submitPaper();
        }}
      />
    </>
  );

  return (
    <Screen>
      {tapAnywhere ? (
        <Pressable
          onPress={toggleRuby}
          // Not announced as one giant button; the visible link stays the
          // accessible way to toggle.
          accessible={false}
          style={styles.tapArea}
        >
          {page}
        </Pressable>
      ) : (
        page
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  paper: { gap: spacing.md },
  paperTitle: { fontSize: 20, fontWeight: '700' },
  // Stands in for the page column, so the sections keep their spacing.
  tapArea: { gap: spacing.xl },
  centered: {
    alignItems: 'center',
    gap: spacing.lg,
  },
  section: { gap: spacing.md },
  sectionTitle: { fontSize: 18, fontWeight: '700' },
  progressBlock: {
    gap: spacing.sm,
  },
  progressHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: spacing.sm,
  },
  eyebrow: {
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 1,
    textTransform: 'uppercase',
    textAlign: 'center',
  },
  toggle: {
    fontSize: 14,
    fontWeight: '600',
  },
  keyHint: {
    fontSize: 12,
    textAlign: 'center',
    marginTop: -spacing.sm,
  },
  testNav: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  answeredCount: { fontSize: 14, fontWeight: '600' },
  feedback: {
    gap: spacing.lg,
    alignItems: 'stretch',
  },
  rewardInline: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: spacing.sm,
  },
  //-- The bamboo in the middle, the star and the KanjiBase pencil at the right edge.
  afterAnswer: {
    minHeight: 30,
    justifyContent: 'center',
    zIndex: 1,
  },
  afterAnswerSide: {
    position: 'absolute',
    right: 0,
    top: 0,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },
  multiplier: { fontSize: 15, fontWeight: '800' },
  comboPill: {
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: 2,
    paddingHorizontal: spacing.md,
    flexShrink: 1,
  },
  comboText: { fontSize: 13, fontWeight: '700' },
  reward: {
    alignItems: 'center',
    gap: spacing.sm,
  },
  heading: {
    fontSize: 22,
    fontWeight: '700',
  },
  errorBody: {
    gap: spacing.lg,
  },
  resultBody: {
    gap: spacing.lg,
    alignItems: 'center',
  },
  score: {
    fontSize: 52,
    fontWeight: '800',
    letterSpacing: -1,
  },
  muted: {
    fontSize: 15,
    lineHeight: 22,
    textAlign: 'center',
  },
  rowActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
    justifyContent: 'center',
  },
});
