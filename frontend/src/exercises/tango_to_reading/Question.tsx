import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import TypedFeedback from '../shared/TypedFeedback';
import TypedQuestion from '../shared/TypedQuestion';
import type { FeedbackProps, QuestionProps } from '../shared/types';

export function Question(props: QuestionProps) {
  const { t } = useI18n();
  return <TypedQuestion {...props} task={t('quiz.writeReading')} />;
}

export function Feedback(props: FeedbackProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { question, result } = props;
  const line = [styles.line, { color: palette.textMuted }];
  return (
    <TypedFeedback {...props}>
      {result.readings && result.readings.length > 1 ? (
        // A word written the same as another (十分: じゅっぷん, じゅうぶん): the
        // reading the answer was compared with and what it means, then each
        // other reading. Any was right.
        <View style={styles.readings}>
          <Text style={line}>
            {t('quiz.readingMeans', {
              word: question.prompt.surface,
              reading: result.expected_text ?? '',
              meaning: result.readings[0].meaning,
            })}
          </Text>
          {result.readings.slice(1).map((other) => (
            <Text key={other.reading} style={line}>
              {other.meaning
                ? t('quiz.alsoRead', { reading: other.reading, meaning: other.meaning })
                : t('quiz.alsoReadOnly', { reading: other.reading })}
            </Text>
          ))}
        </View>
      ) : (
        <Text style={line}>
          {question.prompt.surface} — {result.expected_text}
        </Text>
      )}
    </TypedFeedback>
  );
}

const styles = StyleSheet.create({
  readings: { alignItems: 'flex-start', gap: spacing.xs },
  line: { fontSize: 14, lineHeight: 20 },
});
