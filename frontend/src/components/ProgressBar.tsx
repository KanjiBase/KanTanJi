import React from 'react';
import { StyleSheet, View } from 'react-native';

import { radius, useTheme } from '../theme';

type Props = {
  value: number;
  total: number;
};

export default function ProgressBar({ value, total }: Props) {
  const { palette } = useTheme();
  const ratio = total > 0 ? Math.min(1, Math.max(0, value / total)) : 0;

  return (
    <View
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 0, max: total, now: value }}
      style={[styles.track, { backgroundColor: palette.surfaceAlt }]}
    >
      <View
        style={[styles.fill, { backgroundColor: palette.primary, width: `${ratio * 100}%` }]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  track: {
    height: 8,
    borderRadius: radius.pill,
    overflow: 'hidden',
  },
  fill: {
    height: '100%',
    borderRadius: radius.pill,
  },
});
