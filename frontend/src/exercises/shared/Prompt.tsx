import React, { type ReactNode } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import Card from '../../components/Card';
import Ruby from '../../components/Ruby';
import { useResponsive } from '../../hooks/useResponsive';
import { spacing, useTheme } from '../../theme';
import type { QuizQuestion } from '../../types';

type Props = {
  /** What to do, above the prompt. */
  task: string;
  question: QuizQuestion;
  showRuby?: boolean;
  /** Under the prompt: the furigana toggle. */
  children?: ReactNode;
};

/** The card a question is asked on: a meaning when it has one, else the word. */
export default function Prompt({ task, question, showRuby = false, children }: Props) {
  const { palette } = useTheme();
  const { isWide } = useResponsive();
  const { meaning, segments } = question.prompt;
  return (
    <Card>
      <View style={styles.block}>
        <Text style={[styles.task, { color: palette.primary }]}>{task}</Text>
        {meaning ? (
          <Text style={[styles.meaning, { color: palette.text, fontSize: isWide ? 34 : 26 }]} selectable>
            {meaning}
          </Text>
        ) : (
          <View style={styles.word}>
            {/* A word whose answer is typed is asked for its reading: in kana, there would be nothing to ask. */}
            <Ruby segments={segments} size={isWide ? 52 : 40} showRuby={showRuby} reserveEmpty={false} asWritten={question.answer_type === 'text'} />
          </View>
        )}
        {children}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { alignItems: 'center', gap: spacing.lg },
  task: {
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 1,
    textTransform: 'uppercase',
    textAlign: 'center',
  },
  word: { paddingVertical: spacing.md },
  meaning: { fontWeight: '700', textAlign: 'center', paddingVertical: spacing.md },
});
