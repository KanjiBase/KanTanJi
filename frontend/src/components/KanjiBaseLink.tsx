import React, { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import PencilIcon from './PencilIcon';

type Props = {
  /** The KanjiBase page to open (`lib/kanjibase.ts`). */
  url: string;
  /** What it opens, for screen readers and the tooltip: "Open 日 in KanjiBase". */
  label: string;
};

/**
 * A small round pencil that opens a word's or a kanji's record in KanjiBase,
 * in a new tab (the browser, on a phone), to look at it or correct it there.
 *
 * Like the "?" buttons, it names itself in a tooltip on hover, or on a long
 * press on a touch screen, where a tap still opens the page.
 */
export default function KanjiBaseLink({ url, label }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [showHint, setShowHint] = useState(false);

  return (
    <View style={styles.wrap}>
      <Pressable
        accessibilityRole="link"
        accessibilityLabel={label}
        accessibilityHint={t('nav.opensNewTab')}
        testID="kanjibase-link"
        onPress={() => {
          setShowHint(false);
          void Linking.openURL(url);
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
        <PencilIcon size={16} color={palette.primary} />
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

const SIZE = 30;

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
