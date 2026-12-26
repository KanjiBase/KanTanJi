import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { wrappingText } from '../lib/layout';
import { spacing, useTheme } from '../theme';
import { WIDE_CONTENT_MAX_WIDTH } from './Screen';

/** A bar kept in view under a page: what it is about, and its buttons. */
export default function PageBar({ label, warn = false, children }: { label: string; warn?: boolean; children?: React.ReactNode }) {
  const { palette } = useTheme();
  return (
    <View style={[styles.bar, { backgroundColor: palette.surface, borderColor: palette.border }]}>
      <View style={styles.row}>
        <View style={styles.about}>
          <Text style={[styles.label, { color: warn ? palette.danger : palette.text }]}>{label}</Text>
        </View>
        <View style={styles.buttons}>{children}</View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { borderTopWidth: 1, paddingHorizontal: spacing.lg, paddingVertical: spacing.sm },
  row: {
    width: '100%',
    maxWidth: WIDE_CONTENT_MAX_WIDTH,
    alignSelf: 'center',
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.sm,
  },
  about: wrappingText(180),
  label: { fontSize: 14, lineHeight: 20, fontWeight: '600' },
  buttons: { flexShrink: 1, maxWidth: '100%', flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
});
