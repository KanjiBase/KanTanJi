import React, { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import AnswerOption, { type AnswerState } from '../components/AnswerOption';
import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import KanaDiff from '../components/KanaDiff';
import ProgressBar from '../components/ProgressBar';
import ReadingInput from '../components/ReadingInput';
import Ruby from '../components/Ruby';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useQuizSession } from '../hooks/useQuizSession';
import { useResponsive } from '../hooks/useResponsive';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';

const OPTION_BADGES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

/** Trims the trailing ".0" so a whole score reads "7" rather than "7.0". */
function formatScore(score: number): string {
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}

type Props = {
  deckId?: string;
  mode?: string;
};

export default function QuizScreen({ deckId, mode = 'tango_to_imi' }: Props) {
  const { palette } = useTheme();
  const { navigate } = useNavigation();
  const { isWide, optionColumns } = useResponsive();
  const { isAuthenticated } = useAuth();
  const [showRuby, setShowRuby] = useState(true);

  const quiz = useQuizSession({ deckId, mode });

  if (quiz.status === 'loading') {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={palette.primary} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>Preparing your test…</Text>
        </View>
      </Screen>
    );
  }

  if (quiz.status === 'error' || !quiz.question) {
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.errorBody}>
            <Text style={[styles.heading, { color: palette.text }]}>The test could not start</Text>
            <Banner tone="error">{quiz.error ?? 'Unknown error.'}</Banner>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              Make sure the backend is running and reachable, then try again.
            </Text>
            <View style={styles.rowActions}>
              <Button label="Try again" onPress={quiz.restart} />
              <Button label="Back home" variant="secondary" onPress={() => navigate('home')} />
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  if (quiz.isFinished) {
    const percentage = Math.round((quiz.score / quiz.total) * 100);
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.resultBody}>
            <Text style={[styles.eyebrow, { color: palette.primary }]}>Test finished</Text>
            <Text style={[styles.score, { color: palette.text }]}>
              {formatScore(quiz.score)} / {quiz.total}
            </Text>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {percentage}% correct
              {percentage >= 80
                ? ' — よくできました！'
                : percentage >= 50
                  ? ' — keep going, you are getting there.'
                  : ' — worth another round.'}
            </Text>
            <ProgressBar value={quiz.score} total={quiz.total} />

            {isAuthenticated ? (
              <View style={styles.reward}>
                <Text style={[styles.muted, { color: palette.textMuted }]}>Bamboo earned</Text>
                <BambooBadge amount={quiz.bambooEarned} size="large" prefix="+" />
              </View>
            ) : (
              <Banner>Sign in to earn bamboo for your garden while you practise.</Banner>
            )}

            <View style={styles.rowActions}>
              <Button label="Practise again" onPress={quiz.restart} />
              {isAuthenticated ? (
                <Button label="Go to garden" variant="secondary" onPress={() => navigate('garden')} />
              ) : null}
              <Button label="Back home" variant="secondary" onPress={() => navigate('home')} />
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  const { question, result } = quiz;
  const answered = result !== null;
  const isTyped = question.answer_type === 'text';

  const stateFor = (optionId: string): AnswerState => {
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

  return (
    <Screen>
      <View style={styles.progressBlock}>
        <View style={styles.progressHeader}>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            Question {quiz.questionNumber} of {quiz.total}
          </Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {formatScore(quiz.score)} points
          </Text>
        </View>
        <ProgressBar value={quiz.questionNumber - 1} total={quiz.total} />
      </View>

      <Card>
        <View style={styles.promptBlock}>
          <Text style={[styles.eyebrow, { color: palette.primary }]}>
            {isTyped ? 'Write the reading in hiragana' : 'What does this word mean?'}
          </Text>

          <View style={styles.word}>
            <Ruby
              segments={question.prompt.segments}
              size={isWide ? 52 : 40}
              // A reading exercise would give itself away with furigana on.
              showRuby={!isTyped && showRuby}
            />
          </View>

          {isTyped ? null : (
            <Pressable onPress={() => setShowRuby((current) => !current)} accessibilityRole="button">
              <Text style={[styles.toggle, { color: palette.primary }]}>
                {showRuby ? 'Hide furigana' : 'Show furigana'}
              </Text>
            </Pressable>
          )}
        </View>
      </Card>

      {isTyped ? (
        answered ? null : (
          <ReadingInput onSubmit={quiz.answerText} submitting={quiz.isSubmitting} />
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
                disabled={answered || quiz.isSubmitting}
                onPress={() => quiz.answerChoice(option.id)}
              />
            </View>
          ))}
        </View>
      )}

      {answered ? (
        <View style={styles.feedback}>
          {isTyped ? (
            <Card>
              <View style={styles.typedFeedback}>
                <View style={styles.verdictRow}>
                  <Text style={[styles.verdict, { color: palette.text }]}>
                    {result.score >= 1
                      ? 'Correct'
                      : result.score > 0
                        ? 'One character off — half a point'
                        : 'Not quite'}
                  </Text>
                  <Text style={[styles.points, { color: palette.primary }]}>
                    +{formatScore(result.score)}
                  </Text>
                </View>
                <KanaDiff diff={result.diff} expectedText={result.expected_text ?? ''} />
                <Text style={[styles.mutedLeft, { color: palette.textMuted }]}>
                  {question.prompt.surface} — {result.expected_text}
                </Text>
              </View>
            </Card>
          ) : (
            <Banner tone={feedbackTone}>
              {result.is_correct
                ? `Correct — ${question.prompt.surface} (${question.prompt.reading})`
                : `Not quite. ${question.prompt.surface} (${question.prompt.reading}) means “${
                    question.options.find((option) => option.id === result.correct_option_id)?.text
                  }”.`}
            </Banner>
          )}

          {result.bamboo_awarded > 0 ? (
            <View style={styles.rewardInline}>
              <BambooBadge amount={result.bamboo_awarded} prefix="+" />
            </View>
          ) : null}

          <Button
            label={quiz.isLastQuestion ? 'See results' : 'Next question'}
            onPress={quiz.next}
            fullWidth={!isWide}
          />
        </View>
      ) : null}

      {quiz.error ? <Banner tone="error">{quiz.error}</Banner> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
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
  toggle: {
    fontSize: 14,
    fontWeight: '600',
  },
  options: {
    gap: spacing.md,
  },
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
  },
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
