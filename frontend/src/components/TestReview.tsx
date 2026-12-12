import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { ReviewOption, ReviewQuestion } from '../types';
import Card from './Card';
import KanaDiff from './KanaDiff';
import { mistakeName } from './stats/MistakeList';
import { Badge, type BadgeTone } from './TaskCard';

/** The letters the options were shown with while the test was sat. */
const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

/** "7" rather than "7.0", "0.5" as it is. */
export function formatScore(score: number): string {
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}

/**
 * A handed-in paper, question by question: what was asked, what was answered,
 * the right answer, the teacher's note on a wrong option, and the kind of
 * mistake (the same kinds the statistics count).
 *
 * One list for both places a student reads a paper: straight after handing it
 * in, and later on the results page.
 */
export default function TestReview({ questions }: { questions: ReviewQuestion[] }) {
  return (
    <View style={styles.list}>
      {questions.map((question, index) => (
        <ReviewCard key={`${question.position}-${index}`} question={question} number={index + 1} />
      ))}
    </View>
  );
}

function ReviewCard({ question, number }: { question: ReviewQuestion; number: number }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const tone: BadgeTone =
    question.score >= question.points ? 'success' : question.score > 0 ? 'warning' : 'danger';

  return (
    <Card>
      <View style={styles.card}>
        <View style={styles.head}>
          <Text style={[styles.number, { color: palette.textMuted }]}>
            {t('results.questionNumber', { number })}
          </Text>
          <Badge tone={tone} label={`${formatScore(question.score)} / ${formatScore(question.points)}`} />
        </View>

        <View style={styles.promptBlock}>
          <Text style={[styles.prompt, { color: palette.text }]}>{question.prompt}</Text>
          {question.prompt_note ? (
            <Text style={[styles.muted, { color: palette.textMuted }]}>{question.prompt_note}</Text>
          ) : null}
        </View>

        {question.answer_type === 'choice' ? (
          <ChoiceAnswer question={question} />
        ) : (
          <TypedAnswer question={question} />
        )}

        {!question.is_correct && question.mistakes.length > 0 ? (
          <View style={styles.mistakes}>
            <Text style={[styles.label, { color: palette.textMuted }]}>{t('results.mistakes')}</Text>
            <View style={styles.chips}>
              {question.mistakes.map((kind) => (
                <Badge key={kind} tone="warning" label={mistakeName(kind, t)} />
              ))}
            </View>
          </View>
        ) : null}
      </View>
    </Card>
  );
}

function ChoiceAnswer({ question }: { question: ReviewQuestion }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.options}>
      {question.options.map((option, index) => (
        <OptionLine
          key={option.id}
          option={option}
          letter={LETTERS[index] ?? String(index + 1)}
          picked={option.id === question.picked_option_id}
        />
      ))}
      {question.picked_option_id ? null : (
        <Text style={[styles.muted, { color: palette.danger }]}>{t('results.noAnswer')}</Text>
      )}
    </View>
  );
}

function OptionLine({ option, letter, picked }: { option: ReviewOption; letter: string; picked: boolean }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const wrongPick = picked && !option.is_correct;
  const background = option.is_correct
    ? palette.successSoft
    : wrongPick
      ? palette.dangerSoft
      : palette.surfaceAlt;
  const accent = option.is_correct ? palette.success : wrongPick ? palette.danger : palette.border;
  // Said in words as well as colour: "your answer", "the right answer".
  const tags = [picked ? t('results.yourAnswer') : '', option.is_correct ? t('results.rightAnswer') : '']
    .filter(Boolean)
    .join(' · ');

  return (
    <View style={styles.optionBlock}>
      <View style={[styles.option, { backgroundColor: background, borderColor: accent }]}>
        <View style={[styles.letter, { borderColor: accent }]}>
          <Text style={[styles.letterText, { color: option.is_correct || wrongPick ? accent : palette.textMuted }]}>
            {option.is_correct ? '✓' : wrongPick ? '✗' : letter}
          </Text>
        </View>
        <Text style={[styles.optionText, { color: palette.text }]}>{option.text}</Text>
        {tags ? (
          <Text style={[styles.optionTag, { color: option.is_correct ? palette.success : palette.danger }]}>
            {tags}
          </Text>
        ) : null}
      </View>
      {/* The teacher's word on why it is wrong: most useful under the one you
          picked, but worth reading under any of them. */}
      {!option.is_correct && option.note ? (
        <Text style={[styles.note, { color: palette.textMuted, borderLeftColor: accent }]}>
          {option.note}
        </Text>
      ) : null}
    </View>
  );
}

function TypedAnswer({ question }: { question: ReviewQuestion }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const typed = question.typed ?? '';
  const expected = question.expected_text ?? '';

  return (
    <View style={styles.typed}>
      {typed.trim() === '' ? (
        <>
          <Text style={[styles.muted, { color: palette.danger }]}>{t('results.noAnswer')}</Text>
          <Line label={t('quiz.correctAnswer')} value={expected} color={palette.success} />
        </>
      ) : question.is_correct ? (
        <Line label={t('results.yourAnswer')} value={typed} color={palette.success} />
      ) : (
        <KanaDiff diff={question.diff} expectedText={expected} />
      )}
      {question.model_answer ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {t('results.modelAnswer', { answer: question.model_answer })}
        </Text>
      ) : null}
    </View>
  );
}

function Line({ label, value, color }: { label: string; value: string; color: string }) {
  const { palette } = useTheme();
  return (
    <View style={styles.line}>
      <Text style={[styles.label, { color: palette.textMuted }]}>{label}</Text>
      <Text style={[styles.lineValue, { color }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.md },
  card: { gap: spacing.md },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.md },
  number: { fontSize: 13, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  promptBlock: { gap: spacing.xs },
  prompt: { fontSize: 24, fontWeight: '700' },
  muted: { fontSize: 14, lineHeight: 20 },
  label: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  options: { gap: spacing.sm },
  optionBlock: { gap: spacing.xs },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  letter: {
    width: 26,
    height: 26,
    borderRadius: 13,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  letterText: { fontSize: 13, fontWeight: '800' },
  optionText: { flex: 1, fontSize: 16, fontWeight: '600' },
  optionTag: { fontSize: 12, fontWeight: '700' },
  note: {
    marginLeft: spacing.lg,
    paddingLeft: spacing.sm,
    borderLeftWidth: 3,
    fontSize: 14,
    lineHeight: 20,
    fontStyle: 'italic',
  },
  typed: { gap: spacing.sm },
  line: { gap: spacing.xs },
  lineValue: { fontSize: 22, fontWeight: '700' },
  mistakes: { gap: spacing.xs },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
});
