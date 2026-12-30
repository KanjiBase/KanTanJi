import React from 'react';
import { StyleSheet, View } from 'react-native';

import { CONTENT_MAX_WIDTH, spacing, useTheme } from '../theme';

/**
 * The buttons of a practice session (rate a card, Next), pinned under what
 * scrolls, so a long answer never pushes them out of reach.
 */
export default function SessionFooter({ children }: { children: React.ReactNode }) {
  const { palette } = useTheme();
  return (
    <View style={[styles.bar, { backgroundColor: palette.background, borderTopColor: palette.border }]}>
      <View style={styles.column}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { borderTopWidth: StyleSheet.hairlineWidth, paddingHorizontal: spacing.lg, paddingVertical: spacing.md },
  column: { width: '100%', maxWidth: CONTENT_MAX_WIDTH, alignSelf: 'center', gap: spacing.sm },
});
