import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import AboutWordCard from '../components/AboutWordCard';
import AnswerOption, { type AnswerState } from '../components/AnswerOption';
import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import KanaDiff from '../components/KanaDiff';
import KanjiBaseLink from '../components/KanjiBaseLink';
import ProgressBar from '../components/ProgressBar';
import ReadingInput from '../components/ReadingInput';
import { releaseNote } from '../components/TestCards';
import TestReview from '../components/TestReview';
import Ruby from '../components/Ruby';
import Screen from '../components/Screen';
import { chestName } from '../api/garden';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import type { ExerciseOptions } from '../exercises/base';
import { REQUIRE_KANJI } from '../exercises/imi_to_reading';
import { useQuizSession } from '../hooks/useQuizSession';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { kanjibaseWordUrl } from '../lib/kanjibase';
import { earnsPracticeChest } from '../offline/garden';
import { multiplierFor, payoutRules } from '../offline/payout';
import { radius, spacing, useTheme } from '../theme';

const OPTION_BADGES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

/** Trims the trailing ".0" so a whole score reads "7" rather than "7.0". */
function formatScore(score: number): string {
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}

/** A combo multiplier as shown: "1.5", "2". */
function formatMultiplier(multiplier: number): string {
  return String(Math.round(multiplier * 10) / 10);
}

type Props = {
  deckId?: string;
  mode?: string;
  /** Set when the server created the session — a teacher's test. */
  sessionId?: string;
  /** Deck homework: played here, filed with the teacher when it syncs. */
  assignmentId?: string;
  questionCount?: number;
  lessonKeys?: string[];
  maxLevel?: number;
  labels?: string[];
  /** The exercise's switches that are on. */
  options?: ExerciseOptions;
  /** The language meanings are shown in (missing = the one chosen in Settings). */
  meaningLanguage?: string;
};

export default function QuizScreen({
  deckId,
  mode = 'tango_to_imi',
  sessionId,
  assignmentId,
  questionCount,
  lessonKeys,
  maxLevel,
  labels,
  options,
  meaningLanguage,
}: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const { isWide, isCompact, optionColumns } = useResponsive();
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
    sessionId,
    assignmentId,
    questionCount,
    lessonKeys,
    maxLevel,
    labels,
    options,
    meaningLanguage,
  });
  const isHomework = Boolean(assignmentId ?? quiz.session?.assignment_id);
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

  if (quiz.status === 'error' || !quiz.question) {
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
                <Button label={t('nav.homework')} onPress={() => navigate('homework')} />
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

  const { question, result, isTest } = quiz;
  const answered = result !== null;
  const isTyped = question.answer_type === 'text';
  // Meaning → word: the prompt is a meaning and the options are words.
  const askedMeaning = question.prompt.meaning ?? null;
  const showChoiceRuby =
    choiceRubyOverride?.questionId === question.id
      ? choiceRubyOverride.show
      : answered || choiceRubyPreference;

  //-- While a test is being sat, the only thing an option knows is whether it
  //-- is the one picked. Correctness arrives with the marks, not before.
  const picked = quiz.draft[question.id];
  const pickedOptionId = picked && 'optionId' in picked ? picked.optionId : undefined;
  const draftText = picked && 'text' in picked ? picked.text : '';

  const stateFor = (optionId: string): AnswerState => {
    if (isTest && !answered) return optionId === pickedOptionId ? 'selected' : 'idle';
    if (!answered) return 'idle';
    if (optionId === result.correct_option_id) return 'revealed';
    if (optionId === result.selected_option_id) return 'incorrect';
    return 'muted';
  };

  const feedbackTone = !answered
    ? 'info'
    : result.score >= 1
      ? 'success'
      : result.score > 0
        ? 'info'
        : 'error';

  // On a phone the toggle is the whole screen: a tap anywhere that is not a
  // button shows or hides the furigana. Buttons (the answers, Next) still take
  // their own taps — the innermost pressable wins. Only where furigana exists:
  // a reading exercise hides it on purpose.
  // A word written in kana has no furigana, and neither may all the options.
  const hasFurigana = isTyped
    ? false
    : askedMeaning
      ? question.options.some((option) => option.segments?.some((segment) => segment.ruby))
      : question.prompt.segments.some((segment) => segment.ruby);
  const tapAnywhere = (isCompact || Platform.OS !== 'web') && hasFurigana;
  const toggleRuby = askedMeaning
    ? () =>
        answered
          ? setChoiceRubyOverride({ questionId: question.id, show: !showChoiceRuby })
          : setChoiceRubyPreference(!showChoiceRuby)
    : () => setShowRuby((current) => !current);
  const rubyShown = askedMeaning ? showChoiceRuby : showRuby;
  const toggleLabel = askedMeaning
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
        </View>
        <ProgressBar value={quiz.questionNumber - 1} total={quiz.total} />
      </View>

      <Card>
        <View style={styles.promptBlock}>
          <Text style={[styles.eyebrow, { color: palette.primary }]}>
            {isTyped
              ? // A teacher's question need not ask for a reading.
                isTest
                ? t('quiz.typeAnswer')
                : askedMeaning
                  ? options?.[REQUIRE_KANJI]
                    ? t('quiz.writeWordKanji')
                    : t('quiz.writeWord')
                  : t('quiz.writeReading')
              : askedMeaning
                ? t('quiz.whichWord')
                : t('quiz.whatMeaning')}
          </Text>

          {askedMeaning ? (
            <Text
              style={[styles.meaning, { color: palette.text, fontSize: isWide ? 34 : 26 }]}
              selectable
            >
              {askedMeaning}
            </Text>
          ) : (
            <View style={styles.word}>
              <Ruby
                segments={question.prompt.segments}
                size={isWide ? 52 : 40}
                // A reading exercise would give itself away with furigana on.
                showRuby={!isTyped && showRuby}
                reserveEmpty={false}
              />
            </View>
          )}

          {/* When the prompt is a meaning, the toggle is for the word options
              below; their furigana also appears by itself once answered. */}
          {!hasFurigana ? null : (
            <Pressable onPress={toggleRuby} accessibilityRole="button">
              <Text style={[styles.toggle, { color: palette.primary }]}>{toggleLabel}</Text>
            </Pressable>
          )}
        </View>
      </Card>

      {isTyped ? (
        answered ? null : (
          <ReadingInput
            // A fresh box for every question, with the cursor already in it:
            // practice can be typed answer after answer without reaching for
            // the mouse. Keyed by question so a test, which keeps the box
            // between typed questions, focuses it on each one as well.
            key={question.id}
            autoFocus
            // In a test the box is a draft: it keeps what was typed so coming
            // back to a question shows your answer, and there is no per-question
            // submit — the whole paper goes in at the end.
            value={isTest ? draftText : undefined}
            onChange={isTest ? (text) => quiz.draftAnswer(question.id, { text }) : undefined}
            onSubmit={isTest ? () => undefined : (text) => quiz.answer({ text })}
            hideSubmit={isTest}
            convertRomaji={question.typed_input !== 'text'}
            placeholder={options?.[REQUIRE_KANJI] && askedMeaning ? t('quiz.kanjiPlaceholder') : undefined}
            submitting={quiz.isSubmitting}
          />
        )
      ) : (
        <View style={[styles.options, optionColumns === 2 && styles.optionsGrid]}>
          {question.options.map((option, position) => (
            <View
              key={option.id}
              style={optionColumns === 2 ? styles.optionCellHalf : styles.optionCellFull}
            >
              <AnswerOption
                label={option.text}
                badge={OPTION_BADGES[position] ?? String(position + 1)}
                state={stateFor(option.id)}
                segments={option.segments}
                showReading={showChoiceRuby}
                // A test lets you change your mind right up until you hand in.
                disabled={(answered && !isTest) || quiz.isSubmitting}
                onPress={() =>
                  isTest
                    ? quiz.draftAnswer(question.id, { optionId: option.id })
                    : quiz.answer({ optionId: option.id })
                }
              />
            </View>
          ))}
        </View>
      )}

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
          {isTyped ? (
            <Card>
              <View style={styles.typedFeedback}>
                <View style={styles.verdictRow}>
                  <Text style={[styles.verdict, { color: palette.text }]}>
                    {result.score >= result.points
                      ? t('quiz.correct')
                      : result.score > 0
                        ? t('quiz.halfPoint')
                        : t('quiz.notQuite')}
                  </Text>
                  <Text style={[styles.points, { color: palette.primary }]}>
                    +{formatScore(result.score)}
                  </Text>
                </View>
                <KanaDiff diff={result.diff} expectedText={result.expected_text ?? ''} />
                {result.answer_word ? (
                  // Meaning → word, written: the word that was asked for, with
                  // its kanji and furigana. Always when it has kanji — also
                  // when the answer was the kanji spelling, so the line above
                  // shows just 水 — and otherwise when it differs from that
                  // line (a synonym was compared with).
                  <View style={styles.answerWord}>
                    {result.answer_word.segments.some((segment) => segment.ruby) ||
                    result.answer_word.surface !== result.expected_text ? (
                      <Ruby segments={result.answer_word.segments} size={28} reserveEmpty={false} />
                    ) : null}
                    <Text style={[styles.mutedLeft, { color: palette.textMuted }]}>
                      {askedMeaning}
                    </Text>
                  </View>
                ) : result.readings && result.readings.length > 1 ? (
                  // A word written the same as another (十分: じゅっぷん,
                  // じゅうぶん): the reading the answer was compared with and
                  // what it means, then each other reading. Any was right.
                  <View style={styles.answerWord}>
                    <Text style={[styles.mutedLeft, { color: palette.textMuted }]}>
                      {t('quiz.readingMeans', {
                        word: question.prompt.surface,
                        reading: result.expected_text ?? '',
                        meaning: result.readings[0].meaning,
                      })}
                    </Text>
                    {result.readings.slice(1).map((other) => (
                      <Text
                        key={other.reading}
                        style={[styles.mutedLeft, { color: palette.textMuted }]}
                      >
                        {other.meaning
                          ? t('quiz.alsoRead', { reading: other.reading, meaning: other.meaning })
                          : t('quiz.alsoReadOnly', { reading: other.reading })}
                      </Text>
                    ))}
                  </View>
                ) : (
                  <Text style={[styles.mutedLeft, { color: palette.textMuted }]}>
                    {question.prompt.surface} — {result.expected_text}
                  </Text>
                )}
              </View>
            </Card>
          ) : askedMeaning ? (
            <Banner tone={feedbackTone}>
              {(() => {
                const right = question.options.find(
                  (option) => option.id === result.correct_option_id,
                );
                const word = right?.text ?? '';
                const reading = (right?.segments ?? [])
                  .map((segment) => segment.ruby ?? segment.text)
                  .join('');
                return result.is_correct
                  ? t('quiz.correctFeedback', { word, reading })
                  : t('quiz.wrongWordFeedback', { word, reading, meaning: askedMeaning });
              })()}
            </Banner>
          ) : (
            <Banner tone={feedbackTone}>
              {result.is_correct
                ? t('quiz.correctFeedback', {
                    word: question.prompt.surface,
                    reading: question.prompt.reading,
                  })
                : t('quiz.wrongFeedback', {
                    word: question.prompt.surface,
                    reading: question.prompt.reading,
                    meaning:
                      question.options.find((option) => option.id === result.correct_option_id)
                        ?.text ?? '',
                  })}
            </Banner>
          )}

          {/* Only a session played on the device has it: never a teacher's test. */}
          {result.about ? <AboutWordCard about={result.about} /> : null}

          {result.bamboo_awarded !== 0 || result.kb_entity_id ? (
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
              {result.kb_entity_id ? (
                <View style={styles.afterAnswerSide}>
                  <KanjiBaseLink
                    url={kanjibaseWordUrl(result.kb_entity_id)}
                    label={t('kanjibase.open', {
                      name:
                        question.prompt.surface ||
                        result.answer_word?.surface ||
                        question.options.find((option) => option.id === result.correct_option_id)?.text ||
                        '',
                    })}
                  />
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
  progressBlock: {
    gap: spacing.sm,
  },
  progressHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: spacing.sm,
  },
  promptBlock: {
    alignItems: 'center',
    gap: spacing.lg,
  },
  eyebrow: {
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 1,
    textTransform: 'uppercase',
    textAlign: 'center',
  },
  word: {
    paddingVertical: spacing.md,
  },
  meaning: {
    fontWeight: '700',
    textAlign: 'center',
    paddingVertical: spacing.md,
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
  options: {
    gap: spacing.md,
  },
  testNav: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  answeredCount: { fontSize: 14, fontWeight: '600' },
  optionsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
  },
  optionCellFull: {
    width: '100%',
  },
  optionCellHalf: {
    flexGrow: 1,
    flexBasis: '45%',
  },
  feedback: {
    gap: spacing.lg,
    alignItems: 'stretch',
  },
  typedFeedback: {
    gap: spacing.lg,
  },
  answerWord: {
    alignItems: 'flex-start',
    gap: spacing.xs,
  },
  verdictRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  verdict: {
    fontSize: 18,
    fontWeight: '700',
    flexShrink: 1,
  },
  points: {
    fontSize: 18,
    fontWeight: '800',
  },
  rewardInline: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: spacing.sm,
  },
  //-- The bamboo in the middle, the KanjiBase pencil at the right edge.
  afterAnswer: {
    minHeight: 30,
    justifyContent: 'center',
    zIndex: 1,
  },
  afterAnswerSide: {
    position: 'absolute',
    right: 0,
    top: 0,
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
  mutedLeft: {
    fontSize: 14,
    lineHeight: 20,
  },
  rowActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
    justifyContent: 'center',
  },
});
