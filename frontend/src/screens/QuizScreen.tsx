import React, { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import AnswerOption, { type AnswerState } from '../components/AnswerOption';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ProgressBar from '../components/ProgressBar';
import Ruby from '../components/Ruby';
import Screen from '../components/Screen';
import { useQuizSession } from '../hooks/useQuizSession';
import { useResponsive } from '../hooks/useResponsive';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';

const OPTION_BADGES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

type Props = {
  deckId?: string;
};

export default function QuizScreen({ deckId }: Props) {
  const { palette } = useTheme();
  const { navigate } = useNavigation();
  const { isWide, optionColumns } = useResponsive();
  const [showRuby, setShowRuby] = useState(true);

  const quiz = useQuizSession({ deckId });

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
    const percentage = Math.round((quiz.correctCount / quiz.total) * 100);
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.resultBody}>
            <Text style={[styles.eyebrow, { color: palette.primary }]}>Test finished</Text>
            <Text style={[styles.score, { color: palette.text }]}>
              {quiz.correctCount} / {quiz.total}
            </Text>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {percentage}% correct
              {percentage >= 80
                ? ' — よくできました！'
                : percentage >= 50
                  ? ' — keep going, you are getting there.'
                  : ' — worth another round.'}
            </Text>
            <ProgressBar value={quiz.correctCount} total={quiz.total} />
            <View style={styles.rowActions}>
              <Button label="Practise again" onPress={quiz.restart} />
              <Button label="Back home" variant="secondary" onPress={() => navigate('home')} />
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  const { question, result } = quiz;
  const answered = result !== null;

  const stateFor = (optionId: string): AnswerState => {
    if (!answered) return 'idle';
    if (optionId === result.correct_option_id) return 'revealed';
    if (optionId === result.selected_option_id) return 'incorrect';
    return 'muted';
  };

  return (
    <Screen>
      <View style={styles.progressBlock}>
        <View style={styles.progressHeader}>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            Question {quiz.questionNumber} of {quiz.total}
          </Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {quiz.correctCount} correct
          </Text>
        </View>
        <ProgressBar value={quiz.questionNumber - 1} total={quiz.total} />
      </View>

      <Card>
        <View style={styles.promptBlock}>
          <Text style={[styles.eyebrow, { color: palette.primary }]}>
            What does this word mean?
          </Text>

          <View style={styles.word}>
            <Ruby segments={question.prompt.segments} size={isWide ? 52 : 40} showRuby={showRuby} />
          </View>

          <Pressable onPress={() => setShowRuby((current) => !current)} accessibilityRole="button">
            <Text style={[styles.toggle, { color: palette.primary }]}>
              {showRuby ? 'Hide furigana' : 'Show furigana'}
            </Text>
          </Pressable>
        </View>
      </Card>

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
              onPress={() => quiz.answer(option.id)}
            />
          </View>
        ))}
      </View>

      {answered ? (
        <View style={styles.feedback}>
          <Banner tone={result.is_correct ? 'success' : 'error'}>
            {result.is_correct
              ? `Correct — ${question.prompt.surface} (${question.prompt.reading})`
              : `Not quite. ${question.prompt.surface} (${question.prompt.reading}) means “${
                  question.options.find((option) => option.id === result.correct_option_id)?.text
                }”.`}
          </Banner>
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
