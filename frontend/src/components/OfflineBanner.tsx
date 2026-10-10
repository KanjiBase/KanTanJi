import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useNetwork } from '../context/NetworkContext';
import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';

/**
 * A persistent strip under the header while the backend is unreachable.
 *
 * Deliberately always mounted and conditionally empty rather than mounted
 * conditionally, so appearing and disappearing does not remount the page below.
 */
export default function OfflineBanner() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline, isForcedOffline } = useNetwork();

  if (isOnline) return null;

  return (
    <View
      accessibilityRole="alert"
      style={[styles.bar, { backgroundColor: palette.warningSoft, borderBottomColor: palette.border }]}
    >
      <Text style={[styles.text, { color: palette.warning }]}>
        {isForcedOffline ? t('offline.pinnedBanner') : t('offline.banner')}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    borderBottomWidth: 1,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
    alignItems: 'center',
  },
  text: {
    fontSize: 13,
    fontWeight: '600',
    textAlign: 'center',
  },
});
