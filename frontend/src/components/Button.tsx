import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View, type ViewStyle } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

/** `danger` is soft red, for deleting: the same weight as `secondary`, not a red alarm. */
export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
/** `sm` is for a button that sits beside text in a list row, not under it. */
export type ButtonSize = 'md' | 'sm';

type Props = {
  label: string;
  /** For a label that says too little on its own, such as an arrow. */
  accessibilityLabel?: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  fullWidth?: boolean;
  style?: ViewStyle;
};

export default function Button({
  label,
  accessibilityLabel,
  onPress,
  variant = 'primary',
  size = 'md',
  disabled = false,
  loading = false,
  fullWidth = false,
  style,
}: Props) {
  const { palette } = useTheme();
  const isDisabled = disabled || loading;

  const background: Record<ButtonVariant, string> = {
    primary: palette.primary,
    secondary: palette.surfaceAlt,
    ghost: 'transparent',
    danger: palette.dangerSoft,
  };
  const foreground: Record<ButtonVariant, string> = {
    primary: palette.primaryText,
    secondary: palette.text,
    ghost: palette.primary,
    danger: palette.danger,
  };

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ disabled: isDisabled, busy: loading }}
      disabled={isDisabled}
      onPress={onPress}
      style={({ pressed, hovered }: any) => [
        styles.base,
        size === 'sm' && styles.small,
        {
          backgroundColor: background[variant],
          borderColor:
            variant === 'ghost' ? 'transparent' : variant === 'danger' ? palette.dangerSoft : palette.border,
          opacity: isDisabled ? 0.55 : pressed ? 0.85 : hovered ? 0.92 : 1,
          width: fullWidth ? '100%' : undefined,
        },
        style,
      ]}
    >
      <View style={styles.content}>
        {loading ? <ActivityIndicator size="small" color={foreground[variant]} /> : null}
        <Text
          style={[styles.label, size === 'sm' && styles.smallLabel, { color: foreground[variant] }]}
          numberOfLines={1}
        >
          {label}
        </Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    paddingVertical: spacing.md + 2,
    paddingHorizontal: spacing.xl,
    borderRadius: radius.md,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  small: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
    borderRadius: radius.sm,
  },
  content: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  label: {
    fontSize: 16,
    fontWeight: '600',
    textAlign: 'center',
  },
  smallLabel: { fontSize: 14 },
});
