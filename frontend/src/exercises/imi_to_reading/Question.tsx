import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import Ruby from '../../components/Ruby';
import { useScript } from '../../context/ScriptContext';
import { useI18n } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import TypedFeedback from '../shared/TypedFeedback';
import TypedQuestion from '../shared/TypedQuestion';
import type { FeedbackProps, QuestionProps } from '../shared/types';
import { REQUIRE_KANJI } from '.';

export function Question(props: QuestionProps) {
  const { t } = useI18n();
  const requireKanji = props.options[REQUIRE_KANJI];
  return (
    <TypedQuestion
      {...props}
      task={requireKanji ? t('quiz.writeWordKanji') : t('quiz.writeWord')}
      placeholder={requireKanji ? t('quiz.kanjiPlaceholder') : undefined}
    />
  );
}

export function Feedback(props: FeedbackProps) {
  const { palette } = useTheme();
  const { question, result } = props;
  const word = result.answer_word;
  // The word that was asked for, with its kanji and furigana. Always when it
  // has kanji — also when the answer was the kanji spelling, so the line above
  // shows just 水 — and otherwise when it differs from that line (a synonym
  // was compared with).
  const { write } = useScript();
  const shown = word ? write(word.segments) : null;
  const showWord = shown && (shown.some((segment) => segment.ruby) || shown.map((segment) => segment.text).join('') !== result.expected_text);
  return (
    <TypedFeedback {...props}>
      <View style={styles.word}>
        {showWord ? <Ruby segments={shown} size={28} reserveEmpty={false} asWritten /> : null}
        <Text style={[styles.line, { color: palette.textMuted }]}>{question.prompt.meaning}</Text>
      </View>
    </TypedFeedback>
  );
}

const styles = StyleSheet.create({
  word: { alignItems: 'flex-start', gap: spacing.xs },
  line: { fontSize: 14, lineHeight: 20 },
});
