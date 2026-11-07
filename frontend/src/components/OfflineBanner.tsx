import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';

/**
 * A persistent strip under the header for the things worth interrupting for:
 * the backend is unreachable, a sync came back with changes the server
 * refused, or a sync earned a chest. Everything else about sync lives quietly
 * in the header pill and in Settings.
 *
 * Deliberately always mounted and conditionally empty rather than mounted
 * conditionally, so appearing and disappearing does not remount the page below.
 */
export default function OfflineBanner() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isOnline, isForcedOffline } = useNetwork();
  const { notices, chestsEarned, dismissChests } = useSync();

  if (isOnline && notices.length === 0 && chestsEarned === 0) return null;

  if (isOnline && notices.length === 0) {
    return (
      <Pressable
        accessibilityRole="alert"
        onPress={() => {
          dismissChests();
          navigate('garden');
        }}
        style={[styles.bar, { backgroundColor: palette.successSoft, borderBottomColor: palette.border }]}
      >
        <Text style={[styles.text, { color: palette.success }]}>
          {t('streak.chestEarnedBanner', { count: chestsEarned })}
        </Text>
      </Pressable>
    );
  }

  if (isOnline) {
    return (
      <Pressable
        accessibilityRole="alert"
        onPress={() => navigate('settings')}
        style={[styles.bar, { backgroundColor: palette.dangerSoft, borderBottomColor: palette.border }]}
      >
        <Text style={[styles.text, { color: palette.danger }]}>
          {t('sync.rejectedBanner', { count: notices.length })}
        </Text>
      </Pressable>
    );
  }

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
