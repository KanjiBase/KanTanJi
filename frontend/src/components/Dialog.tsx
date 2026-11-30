import React from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

type Props = {
  visible: boolean;
  title: string;
  /** Optional line under the title saying what this is for. */
  subtitle?: string;
  /** Called by the backdrop, the Android back button and the web Escape key. */
  onClose: () => void;
  children?: React.ReactNode;
  /** Buttons along the bottom. They lay themselves out; just pass them. */
  footer?: React.ReactNode;
  /** A small button in the top-right corner, beside the title. */
  headerAction?: React.ReactNode;
};

/**
 * The shell every modal in the app is built from: backdrop, panel, title.
 *
 * `Modal` is used rather than an absolutely-positioned overlay because it is the
 * one approach that behaves the same on all three platforms — it traps the
 * Android back button, and react-native-web renders it into its own layer so it
 * cannot end up underneath a scrolling page.
 *
 * The body scrolls, because a form in here can be taller than a phone once the
 * keyboard is up.
 */
export default function Dialog({ visible, title, subtitle, onClose, children, footer, headerAction }: Props) {
  const { palette } = useTheme();

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      {/* Tapping outside closes, which is what every dialog on every platform
          does; the panel swallows the press so a tap inside does nothing. */}
      <Pressable style={styles.backdrop} onPress={onClose} accessibilityRole="button">
        <Pressable
          onPress={() => undefined}
          style={[styles.panel, { backgroundColor: palette.surface, borderColor: palette.border }]}
        >
          <View style={styles.headerRow}>
            <View style={styles.header}>
              <Text style={[styles.title, { color: palette.text }]}>{title}</Text>
              {subtitle ? (
                <Text style={[styles.subtitle, { color: palette.textMuted }]}>{subtitle}</Text>
              ) : null}
            </View>
            {headerAction ?? null}
          </View>

          {children ? (
            <ScrollView
              contentContainerStyle={styles.body}
              keyboardShouldPersistTaps="handled"
              showsVerticalScrollIndicator={false}
            >
              {children}
            </ScrollView>
          ) : null}

          {footer ? <View style={styles.footer}>{footer}</View> : null}
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.lg,
    backgroundColor: 'rgba(0, 0, 0, 0.45)',
  },
  panel: {
    width: '100%',
    maxWidth: 440,
    maxHeight: '88%',
    borderWidth: 1,
    borderRadius: radius.lg,
    padding: spacing.xl,
    gap: spacing.md,
  },
  // Above the body, so a tooltip of the header's button can hang over it.
  headerRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.md, zIndex: 1 },
  header: { flex: 1, gap: spacing.xs },
  title: { fontSize: 19, fontWeight: '700' },
  subtitle: { fontSize: 14, lineHeight: 20 },
  body: { gap: spacing.lg, paddingVertical: spacing.xs },
  footer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-end',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
});
