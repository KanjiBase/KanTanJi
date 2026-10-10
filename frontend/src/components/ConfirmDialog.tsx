import React from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';

type Props = {
  visible: boolean;
  title: string;
  /** One or two sentences saying what will actually happen. */
  message?: string;
  confirmLabel: string;
  cancelLabel?: string;
  /** Tints the confirm button red — for anything that throws work away. */
  destructive?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

/**
 * A small yes/no dialog.
 *
 * `Modal` is used rather than an absolutely-positioned overlay because it is the
 * one approach that behaves the same on all three platforms: it traps the
 * Android back button, and react-native-web renders it into its own layer so it
 * cannot end up underneath a scrolling page.
 */
export default function ConfirmDialog({
  visible,
  title,
  message,
  confirmLabel,
  cancelLabel,
  destructive = false,
  onConfirm,
  onCancel,
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      // Android back button and the web Escape key.
      onRequestClose={onCancel}
    >
      {/* Tapping outside cancels, which is what every dialog on every platform
          does; the panel swallows the press so a tap inside does nothing. */}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={cancelLabel ?? t('common.cancel')}
        onPress={onCancel}
        style={[styles.backdrop, { backgroundColor: 'rgba(0, 0, 0, 0.45)' }]}
      >
        <Pressable
          onPress={() => undefined}
          style={[
            styles.panel,
            { backgroundColor: palette.surface, borderColor: palette.border },
          ]}
        >
          <Text style={[styles.title, { color: palette.text }]}>{title}</Text>
          {message ? (
            <Text style={[styles.message, { color: palette.textMuted }]}>{message}</Text>
          ) : null}

          <View style={styles.actions}>
            <Button
              label={cancelLabel ?? t('common.cancel')}
              variant="secondary"
              onPress={onCancel}
              style={styles.action}
            />
            <Button
              label={confirmLabel}
              onPress={onConfirm}
              style={
                destructive
                  ? { ...styles.action, backgroundColor: palette.danger, borderColor: palette.danger }
                  : styles.action
              }
            />
          </View>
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
  },
  panel: {
    width: '100%',
    maxWidth: 400,
    borderWidth: 1,
    borderRadius: radius.lg,
    padding: spacing.xl,
    gap: spacing.md,
  },
  title: {
    fontSize: 19,
    fontWeight: '700',
  },
  message: {
    fontSize: 15,
    lineHeight: 22,
  },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-end',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
  action: {
    flexGrow: 1,
    flexBasis: 120,
  },
});
