import React, { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import PencilIcon from './PencilIcon';

type Props = {
  /** What it does, for screen readers and the tooltip: "Open 日 in KanjiBase". */
  label: string;
} & (
  | { /** The KanjiBase page to open (`lib/kanjibase.ts`). */ url: string; onPress?: never }
  | { url?: never; /** Edits here instead, for a word that is the learner's own. */ onPress: () => void }
);

/**
 * A small round pencil that opens a word's or a kanji's record in KanjiBase,
 * in a new tab (the browser, on a phone), to look at it or correct it there;
 * or, for a word of the learner's own deck, edits it here (`onPress`).
 *
 * Like the "?" buttons, it names itself in a tooltip on hover, or on a long
 * press on a touch screen, where a tap still opens the page.
 */
export default function KanjiBaseLink({ url, label, onPress }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [showHint, setShowHint] = useState(false);

  return (
    <View style={styles.wrap}>
      <Pressable
        accessibilityRole={url ? 'link' : 'button'}
        accessibilityLabel={label}
        accessibilityHint={url ? t('nav.opensNewTab') : undefined}
        testID={url ? 'kanjibase-link' : 'edit-word'}
        onPress={() => {
          setShowHint(false);
          if (url) void Linking.openURL(url);
          else onPress?.();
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
        <PencilIcon size={14} color={palette.primary} />
      </Pressable>
      {showHint ? (
        <View
          pointerEvents="none"
          style={[styles.tooltip, { backgroundColor: palette.text, shadowColor: palette.text }]}
        >
          <Text style={[styles.tooltipText, { color: palette.background }]}>{label}</Text>
        </View>
      ) : null}
    </View>
  );
}

const SIZE = 26;

const styles = StyleSheet.create({
  wrap: { alignItems: 'flex-end', zIndex: 2 },
  button: {
    width: SIZE,
    height: SIZE,
    borderRadius: SIZE / 2,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tooltip: {
    position: 'absolute',
    top: SIZE + spacing.xs,
    right: 0,
    width: 200,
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
