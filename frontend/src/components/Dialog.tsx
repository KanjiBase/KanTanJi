import React from 'react';
import { Modal, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { useTakenEdges } from '../hooks/useTakenEdges';
import { radius, spacing, useTheme } from '../theme';
import PopupBackdrop from './PopupBackdrop';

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
  /** For a whole form with lists side by side, not a question. */
  wide?: boolean;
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
 *
 * The panel comes before the backdrop and can hold the focus, so a key pressed
 * as the dialog opens lands on the panel and does nothing. See PopupBackdrop.
 */
export default function Dialog({ visible, title, subtitle, onClose, children, footer, headerAction, wide = false }: Props) {
  const { palette } = useTheme();
  const taken = useTakenEdges();

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View
        style={[
          styles.backdrop,
          {
            paddingTop: spacing.lg + taken.top,
            paddingRight: spacing.lg + taken.right,
            paddingBottom: spacing.lg + taken.bottom,
            paddingLeft: spacing.lg + taken.left,
          },
        ]}
      >
        {/* Focusable by script only (tabIndex -1): it is where the focus
            starts, not a stop on the way through with Tab. */}
        <View
          tabIndex={-1}
          style={[styles.panel, wide && styles.wide, { backgroundColor: palette.surface, borderColor: palette.border }]}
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
        </View>
        {/* Tapping outside closes, which is what every dialog on every
            platform does. It lies under the panel, so a tap on the panel
            never reaches it. */}
        <PopupBackdrop onClose={onClose} />
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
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
    // Above the backdrop, which comes after it.
    zIndex: 1,
    // The focus starts here on the web; no ring around the whole dialog. Web
    // only: on a View, native React Native rejects `none` and logs an error.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  },
  wide: { maxWidth: 860 },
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
