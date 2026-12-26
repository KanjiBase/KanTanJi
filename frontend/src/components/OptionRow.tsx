import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

export type Choice<T extends string> = {
  value: T;
  label: string;
  /** Small colour dot, used by the theme picker. */
  swatch?: string;
};

type Props<T extends string> = {
  choices: Choice<T>[];
  selected: T;
  onSelect: (value: T) => void;
  /** `sm` for filters, which should not look like the page's main choice. */
  size?: 'md' | 'sm';
};

/** A row of mutually exclusive pills. Wraps on narrow screens. */
export default function OptionRow<T extends string>({
  choices,
  selected,
  onSelect,
  size = 'md',
}: Props<T>) {
  const { palette } = useTheme();

  return (
    <View style={styles.row}>
      {choices.map((choice) => {
        const active = choice.value === selected;
        return (
          <Pressable
            key={choice.value}
            accessibilityRole="radio"
            aria-checked={active}
            onPress={() => onSelect(choice.value)}
            style={({ hovered }: any) => [
              styles.pill,
              size === 'sm' && styles.smallPill,
              {
                backgroundColor: active ? palette.primarySoft : palette.surface,
                borderColor: active
                  ? palette.primary
                  : hovered
                    ? palette.textMuted
                    : palette.border,
              },
            ]}
          >
            {choice.swatch ? (
              <View style={[styles.swatch, { backgroundColor: choice.swatch }]} />
            ) : null}
            <Text
              style={[
                styles.label,
                size === 'sm' && styles.smallLabel,
                { color: active ? palette.primary : palette.textMuted },
              ]}
            >
              {choice.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    // Inside another wrapping row it wraps too, instead of running over the edge.
    maxWidth: '100%',
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  smallPill: {
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
    borderWidth: 1,
  },
  swatch: {
    width: 14,
    height: 14,
    borderRadius: 7,
  },
  label: {
    fontSize: 14,
    fontWeight: '600',
  },
  smallLabel: { fontSize: 13 },
});
