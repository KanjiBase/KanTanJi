import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { wrappingText } from '../lib/layout';
import { spacing, useTheme } from '../theme';

type Props = {
  title: string;
  subtitle?: string;
  /** The page's one occasional action (create a class, join one, a new test). */
  action?: React.ReactNode;
};

/**
 * A page's title, with its main action beside it rather than in a card of its
 * own: creating or joining something is occasional, so it should not take up
 * the top of the page on every visit.
 */
export default function PageHeader({ title, subtitle, action }: Props) {
  const { palette } = useTheme();

  return (
    <View style={styles.row}>
      <View style={styles.text}>
        <Text style={[styles.title, { color: palette.text }]}>{title}</Text>
        {subtitle ? (
          <Text style={[styles.subtitle, { color: palette.textMuted }]}>{subtitle}</Text>
        ) : null}
      </View>
      {action ? <View style={styles.action}>{action}</View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  text: { ...wrappingText(280), gap: spacing.xs },
  title: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  subtitle: { fontSize: 15, lineHeight: 22 },
  action: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, maxWidth: '100%' },
});
