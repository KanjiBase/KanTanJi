import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { CONTENT_MAX_WIDTH, spacing, useTheme } from '../theme';
import ProgressBar from './ProgressBar';

type Props = {
  /** Done so far, of `total`. */
  value: number;
  total: number;
  /** Ends the session early; no cross when it cannot be ended (homework, a test). */
  onClose?: (() => void) | null;
  /** Short things beside the bar: the score, a combo. */
  children?: React.ReactNode;
};

/**
 * The top of a practice session, pinned above what scrolls: one row of
 * progress and a cross to stop, so the card below gets the height.
 */
export default function SessionBar({ value, total, onClose, children }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={[styles.bar, { backgroundColor: palette.background, borderBottomColor: palette.border }]}>
      <View style={styles.row}>
        {onClose ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t('review.stop')}
            onPress={onClose}
            hitSlop={8}
            style={({ hovered }: any) => [styles.close, hovered && { backgroundColor: palette.surfaceAlt }]}
          >
            <Text style={[styles.closeMark, { color: palette.textMuted }]}>✕</Text>
          </Pressable>
        ) : null}
        <View style={styles.progress}>
          <ProgressBar value={value} total={total} />
        </View>
        <Text
          accessibilityLabel={t('review.position', { position: Math.min(value + 1, total), total })}
          style={[styles.count, { color: palette.textMuted }]}
        >{`${Math.min(value + 1, total)}/${total}`}</Text>
        {children}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { borderBottomWidth: StyleSheet.hairlineWidth, paddingHorizontal: spacing.lg, paddingVertical: spacing.sm },
  row: {
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  close: { width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
  closeMark: { fontSize: 18, fontWeight: '700' },
  progress: { flex: 1 },
  count: { fontSize: 13, fontVariant: ['tabular-nums'] },
});
