import React from 'react';
import { StyleSheet, View } from 'react-native';

import { useTheme } from '../../theme';

type Props = {
  /** 0..1; ``null`` draws only the track. */
  value: number | null;
  /** The fill; the track is a soft step of the same colour. */
  tone?: 'primary' | 'danger' | 'warning' | 'success';
  height?: number;
};

/** A thin horizontal share, for an accuracy beside its number. */
export default function Meter({ value, tone = 'primary', height = 8 }: Props) {
  const { palette } = useTheme();
  const fill = { primary: palette.primary, danger: palette.danger, warning: palette.warning, success: palette.success }[tone];
  const track = {
    primary: palette.primarySoft,
    danger: palette.dangerSoft,
    warning: palette.warningSoft,
    success: palette.successSoft,
  }[tone];
  const share = value === null ? 0 : Math.max(0, Math.min(1, value));
  return (
    <View
      style={[styles.track, { backgroundColor: track, height, borderRadius: height / 2 }]}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      {share > 0 ? (
        <View style={{ width: `${share * 100}%`, height, borderRadius: height / 2, backgroundColor: fill }} />
      ) : null}
    </View>
  );
}

/** The tone an accuracy is drawn in, by the report's thresholds. */
export function toneFor(
  accuracy: number | null,
  thresholds: { weak: number; strong: number },
): 'danger' | 'warning' | 'success' | 'primary' {
  if (accuracy === null) return 'primary';
  if (accuracy < thresholds.weak) return 'danger';
  if (accuracy >= thresholds.strong) return 'success';
  return 'warning';
}

const styles = StyleSheet.create({
  track: { width: '100%', overflow: 'hidden' },
});
