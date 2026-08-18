import React from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { CONTENT_MAX_WIDTH, spacing, useTheme } from '../theme';

type Props = {
  children: React.ReactNode;
  /** Centres a single card vertically -- used by the login screen. */
  centerContent?: boolean;
};

/**
 * Page shell: full-bleed background, scrollable body and a content column that
 * stays readable on a wide desktop window while filling a phone screen.
 */
export default function Screen({ children, centerContent = false }: Props) {
  const { palette } = useTheme();

  return (
    <ScrollView
      style={{ backgroundColor: palette.background }}
      contentContainerStyle={[styles.scroll, centerContent && styles.centered]}
      keyboardShouldPersistTaps="handled"
    >
      <View style={[styles.column, { maxWidth: CONTENT_MAX_WIDTH }]}>{children}</View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  scroll: {
    flexGrow: 1,
    alignItems: 'center',
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.xl,
  },
  centered: {
    justifyContent: 'center',
  },
  column: {
    width: '100%',
    gap: spacing.xl,
  },
});
