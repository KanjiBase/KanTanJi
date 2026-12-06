import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';
import type { RubySegment } from '../types';
import Ruby from './Ruby';

/**
 * `selected` is the test state: picked, but not yet marked. It deliberately
 * reads as a choice rather than as a verdict — no green, no red — because a
 * test reveals nothing until the paper is handed in.
 */
export type AnswerState =
  | 'idle'
  | 'selected'
  | 'correct'
  | 'incorrect'
  | 'revealed'
  | 'muted';

type Props = {
  label: string;
  /** A, B, C, D — lets keyboard users and screen readers refer to an option. */
  badge: string;
  state: AnswerState;
  disabled: boolean;
  onPress: () => void;
  /**
   * An option that is a Japanese word (meaning → word): shown large, with its
   * furigana once `showReading` is on — after answering, so the reading does
   * not give the word away but you still learn what the look-alikes were.
   */
  segments?: RubySegment[] | null;
  showReading?: boolean;
};

export default function AnswerOption({
  label,
  badge,
  state,
  disabled,
  onPress,
  segments,
  showReading = false,
}: Props) {
  const { palette } = useTheme();

  const colors: Record<AnswerState, { background: string; border: string; text: string }> = {
    idle: { background: palette.surface, border: palette.border, text: palette.text },
    selected: {
      background: palette.primarySoft,
      border: palette.primary,
      text: palette.primary,
    },
    correct: { background: palette.successSoft, border: palette.success, text: palette.success },
    incorrect: { background: palette.dangerSoft, border: palette.danger, text: palette.danger },
    revealed: { background: palette.successSoft, border: palette.success, text: palette.success },
    muted: { background: palette.surface, border: palette.border, text: palette.textMuted },
  };
  const tone = colors[state];

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Option ${badge}: ${label}`}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed, hovered }: any) => [
        styles.option,
        {
          backgroundColor: tone.background,
          borderColor: hovered && state === 'idle' ? palette.primary : tone.border,
          opacity: state === 'muted' ? 0.6 : pressed ? 0.9 : 1,
        },
      ]}
    >
      <View style={[styles.badge, { borderColor: tone.border }]}>
        <Text style={[styles.badgeText, { color: tone.text }]}>{badge}</Text>
      </View>
      {segments && segments.length > 0 ? (
        <View style={styles.word}>
          <Ruby
            segments={segments}
            size={26}
            showRuby={showReading}
            color={tone.text}
            selectable={false}
          />
        </View>
      ) : (
        <Text style={[styles.label, { color: tone.text }]}>{label}</Text>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.lg,
    paddingHorizontal: spacing.lg,
    minHeight: 60,
  },
  badge: {
    width: 28,
    height: 28,
    borderRadius: radius.sm,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badgeText: {
    fontSize: 13,
    fontWeight: '700',
  },
  word: {
    flexShrink: 1,
    alignItems: 'flex-start',
  },
  label: {
    flexShrink: 1,
    fontSize: 16,
    lineHeight: 22,
    fontWeight: '500',
  },
});
