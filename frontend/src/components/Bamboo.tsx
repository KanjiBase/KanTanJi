import React from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

const BAMBOO_ICON = require('../../assets/bamboo.png');

export function BambooIcon({ size = 18 }: { size?: number }) {
  return (
    <Image
      source={BAMBOO_ICON}
      accessibilityLabel="bamboo"
      resizeMode="contain"
      style={{ width: size, height: size }}
    />
  );
}

type BadgeProps = {
  amount: number;
  size?: 'small' | 'large';
  /** Prefix for reward callouts, e.g. "+" */
  prefix?: string;
  /**
   * A change rather than a balance: "+15", or "−10" in the danger colour for
   * bamboo a mistake took. Replaces `prefix`.
   */
  signed?: boolean;
};

/** The bamboo currency, shown the same way everywhere. */
export default function BambooBadge({ amount, size = 'small', prefix = '', signed = false }: BadgeProps) {
  const { palette } = useTheme();
  const large = size === 'large';
  const loss = signed && amount < 0;
  // A true minus sign, not a hyphen.
  const shown = signed ? `${amount < 0 ? '−' : '+'}${Math.abs(amount)}` : `${prefix}${amount}`;

  return (
    <View
      style={[
        styles.badge,
        large && styles.badgeLarge,
        loss
          ? { backgroundColor: palette.dangerSoft, borderColor: palette.danger }
          : { backgroundColor: palette.surfaceAlt, borderColor: palette.border },
      ]}
    >
      <BambooIcon size={large ? 24 : 16} />
      <Text
        style={[styles.amount, large && styles.amountLarge, { color: loss ? palette.danger : palette.text }]}
      >
        {shown}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
  },
  badgeLarge: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  amount: {
    fontSize: 14,
    fontWeight: '700',
  },
  amountLarge: {
    fontSize: 20,
  },
});
