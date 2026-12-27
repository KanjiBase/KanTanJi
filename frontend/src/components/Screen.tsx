import React from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { CONTENT_MAX_WIDTH, spacing, useTheme } from '../theme';

type Props = {
  children: React.ReactNode;
  /** Centres a single card vertically -- used by the login screen. */
  centerContent?: boolean;
  /** A wider column, for a page laid out in two columns on a desktop. */
  wide?: boolean;
  /**
   * A bar pinned to the bottom, outside the scrolling body, so it stays in
   * view however far the page scrolls (the deck builder's save bar).
   */
  footer?: React.ReactNode;
  /** A bar pinned to the top, outside the scrolling body (a session's progress). */
  header?: React.ReactNode;
};

/** The column's widest for `wide` pages. */
export const WIDE_CONTENT_MAX_WIDTH = 1240;

/**
 * Page shell: full-bleed background, scrollable body and a content column that
 * stays readable on a wide desktop window while filling a phone screen.
 */
export default function Screen({ children, centerContent = false, wide = false, footer, header }: Props) {
  const { palette } = useTheme();

  const body = (
    <ScrollView
      style={{ backgroundColor: palette.background }}
      contentContainerStyle={[styles.scroll, centerContent && styles.centered]}
      keyboardShouldPersistTaps="handled"
    >
      <View style={[styles.column, { maxWidth: wide ? WIDE_CONTENT_MAX_WIDTH : CONTENT_MAX_WIDTH }]}>
        {children}
      </View>
    </ScrollView>
  );
  if (!footer && !header) return body;
  return (
    <View style={[styles.framed, { backgroundColor: palette.background }]}>
      {header}
      {body}
      {footer}
    </View>
  );
}

const styles = StyleSheet.create({
  framed: { flex: 1 },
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
