import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

type Props = {
  tone?: 'info' | 'error' | 'success';
  children: React.ReactNode;
};

export default function Banner({ tone = 'info', children }: Props) {
  const { palette } = useTheme();

  const backgrounds = {
    info: palette.surfaceAlt,
    error: palette.dangerSoft,
    success: palette.successSoft,
  } as const;
  const colors = {
    info: palette.textMuted,
    error: palette.danger,
    success: palette.success,
  } as const;

  return (
    <View style={[styles.banner, { backgroundColor: backgrounds[tone] }]}>
      <Text style={[styles.text, { color: colors[tone] }]}>{children}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  text: {
    fontSize: 14,
    lineHeight: 20,
    fontWeight: '500',
  },
});
