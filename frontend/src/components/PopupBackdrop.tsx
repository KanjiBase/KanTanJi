import React from 'react';
import { Pressable, StyleSheet } from 'react-native';

import { useI18n } from '../i18n';

type Props = {
  onClose: () => void;
};

/**
 * The area around a popup: a press on it closes the popup.
 *
 * Render it as the LAST child of the popup's container, after the panel, and
 * give the panel `zIndex: 1` and `tabIndex={-1}`. The order is what matters:
 * on the web the Modal hands the focus, as it opens, to the first element
 * inside that can take it. When that was this backdrop, which is a button,
 * the first Space or Enter pressed it and the popup shut straight away. Now
 * the panel takes the focus, and a key pressed on it does nothing.
 *
 * Out of the Tab order too: an invisible button the size of the screen is no
 * place for the keyboard to land. Escape closes a popup on the web, and a
 * screen reader still finds it as "Close".
 */
export default function PopupBackdrop({ onClose }: Props) {
  const { t } = useI18n();
  return (
    <Pressable
      onPress={onClose}
      accessibilityRole="button"
      accessibilityLabel={t('common.close')}
      tabIndex={-1}
      style={StyleSheet.absoluteFill}
    />
  );
}
