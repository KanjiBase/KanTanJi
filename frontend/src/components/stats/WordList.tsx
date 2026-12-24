import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import type { StatsThresholds, WordStat } from '../../types';
import { percent } from './format';
import StarButton from '../StarButton';
import Meter, { toneFor } from './Meter';

type Props = {
  words: WordStat[];
  thresholds: StatsThresholds;
  /** Your own words: each can be made a favourite. */
  starred?: boolean;
};

/** Words, each with its accuracy and the wrong answer given most often. */
export default function WordList({ words, thresholds, starred = false }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();

  return (
    <View style={styles.wrapper}>
      {words.map((word) => (
        <View key={word.key} style={[styles.row, { borderColor: palette.border }]}>
          <View style={styles.grow}>
            <Text style={[styles.word, { color: palette.text }]}>
              {word.word}
              {word.reading && word.reading !== word.word ? (
                <Text style={[styles.reading, { color: palette.textMuted }]}> 【{word.reading}】</Text>
              ) : null}
            </Text>
            <Text style={[styles.muted, { color: palette.textMuted }]} numberOfLines={2}>
              {word.meaning}
            </Text>
            {word.typical_wrong ? (
              <Text style={[styles.muted, { color: palette.text }]}>
                {t('stats.typicalWrong', { answer: word.typical_wrong, count: word.typical_wrong_count })}
              </Text>
            ) : null}
          </View>
          <View style={styles.numbers}>
            <Text style={[styles.value, { color: palette.text }]}>{percent(word.accuracy, language)}</Text>
            <Meter value={word.accuracy} tone={toneFor(word.accuracy, thresholds)} height={6} />
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {t('stats.answersCount', { count: word.answers })}
            </Text>
          </View>
          {starred && word.item ? <StarButton item={word.item} name={word.word} /> : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.md },
  row: { flexDirection: 'row', gap: spacing.lg, borderTopWidth: 1, paddingTop: spacing.md },
  grow: { flex: 1, gap: 2 },
  word: { fontSize: 17, fontWeight: '600' },
  reading: { fontSize: 14, fontWeight: '400' },
  muted: { fontSize: 13, lineHeight: 19 },
  numbers: { width: 110, gap: 4, alignItems: 'flex-end' },
  value: { fontSize: 16, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
