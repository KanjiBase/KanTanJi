import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, useTheme } from '../theme';
import type { DiffCell } from '../types';

type Props = {
  diff: DiffCell[];
  expectedText: string;
};

/** What was typed and the right reading, as one line of text for a screen reader. */
const typedOf = (diff: DiffCell[]) => diff.map((cell) => cell.actual ?? '').join('');

/**
 * The answer as one line: what was typed and right in plain text, what was
 * typed wrong struck through in red, and what was missing or meant instead in
 * green beside it, so the right reading reads straight off the green and
 * plain characters.
 */
export default function KanaDiff({ diff, expectedText }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const wrong = { color: palette.danger, backgroundColor: palette.dangerSoft, textDecorationLine: 'line-through' as const };
  const missed = { color: palette.success, backgroundColor: palette.successSoft, fontWeight: '800' as const };
  const cells = diff.length ? diff : [{ status: 'missing' as const, expected: expectedText, actual: null }];

  return (
    <View
      style={styles.chars}
      accessible
      accessibilityLabel={`${t('quiz.youTyped')}: ${typedOf(diff) || '—'}. ${t('quiz.correctAnswer')}: ${expectedText}`}
    >
      {cells.map((cell, index) => (
        <React.Fragment key={index}>
          {cell.actual !== null ? (
            <Text style={[styles.char, cell.status === 'match' ? { color: palette.text } : wrong]}>{cell.actual}</Text>
          ) : null}
          {cell.status !== 'match' && cell.expected !== null ? (
            <Text style={[styles.char, missed]}>{cell.expected}</Text>
          ) : null}
        </React.Fragment>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  chars: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
  },
  char: {
    fontSize: 26,
    lineHeight: 36,
    fontWeight: '600',
    borderRadius: radius.sm,
    paddingHorizontal: 1,
  },
});
