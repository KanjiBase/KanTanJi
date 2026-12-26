import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

type Props = {
  on: boolean;
  onChange: (on: boolean) => void;
  label: string;
  /** What it switches, for a screen reader. */
  accessibilityLabel?: string;
  disabled?: boolean;
};

/** Something that is on or off, with its name beside it. */
export default function Toggle({ on, onChange, label, accessibilityLabel, disabled = false }: Props) {
  const { palette } = useTheme();
  return (
    <Pressable
      accessibilityRole="switch"
      accessibilityLabel={accessibilityLabel ?? label}
      aria-checked={on}
      disabled={disabled}
      hitSlop={8}
      onPress={() => onChange(!on)}
      style={[styles.row, disabled && styles.disabled]}
    >
      <View style={[styles.track, { backgroundColor: on ? palette.primary : palette.border }]}>
        <View style={[styles.knob, { backgroundColor: palette.surface }, on && styles.on]} />
      </View>
      <Text style={[styles.label, { color: on ? palette.text : palette.textMuted }]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.xs },
  disabled: { opacity: 0.5 },
  track: { width: 38, height: 22, borderRadius: radius.pill, padding: 2 },
  knob: { width: 18, height: 18, borderRadius: radius.pill },
  on: { marginLeft: 16 },
  label: { fontSize: 14, fontWeight: '600' },
});
