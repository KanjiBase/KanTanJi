import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

type Props = {
  /** What it does, for screen readers. */
  label: string;
  /** Shown in a small tooltip while hovered (or held, on a touch screen). */
  hint: string;
  onPress: () => void;
};

/**
 * A small round "?" in the top-right corner of its parent, with a tooltip.
 *
 * The parent must be positioned (any plain ``View`` is). On a pointer device
 * the tooltip follows the hover; a touch screen has no hover, so a long press
 * shows it instead — a tap still does the action.
 */
export default function HelpButton({ label, hint, onPress }: Props) {
  const { palette } = useTheme();
  const [showHint, setShowHint] = useState(false);

  return (
    <View style={styles.corner} pointerEvents="box-none">
      {showHint ? (
        <View
          pointerEvents="none"
          style={[styles.tooltip, { backgroundColor: palette.text, shadowColor: palette.text }]}
        >
          <Text style={[styles.tooltipText, { color: palette.background }]}>{hint}</Text>
        </View>
      ) : null}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityHint={hint}
        onPress={() => {
          setShowHint(false);
          onPress();
        }}
        onHoverIn={() => setShowHint(true)}
        onHoverOut={() => setShowHint(false)}
        onLongPress={() => setShowHint(true)}
        onPressOut={() => setShowHint(false)}
        style={({ hovered, pressed }: any) => [
          styles.button,
          {
            backgroundColor: hovered || pressed ? palette.primarySoft : palette.surface,
            borderColor: hovered || pressed ? palette.primary : palette.border,
          },
        ]}
      >
        <Text style={[styles.mark, { color: palette.primary }]}>?</Text>
      </Pressable>
    </View>
  );
}

const SIZE = 28;

const styles = StyleSheet.create({
  corner: {
    position: 'absolute',
    top: spacing.sm,
    right: spacing.sm,
    alignItems: 'flex-end',
    zIndex: 2,
  },
  button: {
    width: SIZE,
    height: SIZE,
    borderRadius: SIZE / 2,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  mark: { fontSize: 15, fontWeight: '800', lineHeight: 18 },
  tooltip: {
    position: 'absolute',
    top: SIZE + spacing.xs,
    right: 0,
    width: 220,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.sm,
    borderRadius: radius.md,
    shadowOpacity: 0.2,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 4,
  },
  tooltipText: { fontSize: 13, lineHeight: 18 },
});
