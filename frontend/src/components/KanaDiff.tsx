import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { DiffCell } from '../types';

type Props = {
  diff: DiffCell[];
  expectedText: string;
};

/**
 * Shows the typed reading with the wrong characters highlighted, and the
 * correct reading underneath with the characters that were missed picked out.
 */
export default function KanaDiff({ diff, expectedText }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  const typedCells = diff.filter((cell) => cell.actual !== null);
  const expectedCells = diff.filter((cell) => cell.expected !== null);

  return (
    <View style={styles.wrapper}>
      <Row label={t('quiz.youTyped')}>
        {typedCells.map((cell, index) => {
          const wrong = cell.status !== 'match';
          return (
            <Text
              key={`typed-${index}`}
              style={[
                styles.char,
                {
                  color: wrong ? palette.danger : palette.text,
                  backgroundColor: wrong ? palette.dangerSoft : 'transparent',
                  // `extra` means the character does not belong at all.
                  textDecorationLine: cell.status === 'extra' ? 'line-through' : 'none',
                },
              ]}
            >
              {cell.actual}
            </Text>
          );
        })}
      </Row>

      <Row label={t('quiz.correctAnswer')}>
        {expectedCells.map((cell, index) => {
          const missed = cell.status !== 'match';
          return (
            <Text
              key={`expected-${index}`}
              style={[
                styles.char,
                {
                  color: missed ? palette.success : palette.textMuted,
                  backgroundColor: missed ? palette.successSoft : 'transparent',
                  fontWeight: missed ? '800' : '600',
                },
              ]}
            >
              {cell.expected}
            </Text>
          );
        })}
        {expectedCells.length === 0 ? (
          <Text style={[styles.char, { color: palette.success }]}>{expectedText}</Text>
        ) : null}
      </Row>
    </View>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  const { palette } = useTheme();
  return (
    <View style={styles.row}>
      <Text style={[styles.label, { color: palette.textMuted }]}>{label}</Text>
      <View style={styles.chars}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    gap: spacing.md,
  },
  row: {
    gap: spacing.xs,
  },
  label: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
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
    paddingHorizontal: 2,
  },
});
