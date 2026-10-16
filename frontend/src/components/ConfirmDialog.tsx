import React from 'react';
import { StyleSheet } from 'react-native';

import { useI18n } from '../i18n';
import { useTheme } from '../theme';
import Button from './Button';
import Dialog from './Dialog';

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

/** A yes/no question. Everything but the two buttons comes from `Dialog`. */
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
    <Dialog
      visible={visible}
      title={title}
      subtitle={message}
      onClose={onCancel}
      footer={
        <>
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
        </>
      }
    />
  );
}

const styles = StyleSheet.create({
  action: {
    flexGrow: 1,
    flexBasis: 120,
  },
});
