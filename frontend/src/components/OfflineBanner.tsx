import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';

type Props = {
  /** The user closed the offline notice; it stays closed until back online. */
  offlineHidden: boolean;
  onHideOffline: () => void;
};

/**
 * A persistent strip under the header for the things worth interrupting for:
 * the backend is unreachable, a sync came back with changes the server
 * refused, or a sync earned a chest. Everything else about sync lives quietly
 * in the header pill and in Settings.
 *
 * Deliberately always mounted and conditionally empty rather than mounted
 * conditionally, so appearing and disappearing does not remount the page below.
 */
export default function OfflineBanner({ offlineHidden, onHideOffline }: Props) {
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

  // Offline can last a while, and on a phone the strip costs real room: it can
  // be hidden, and the header then shows an offline icon that brings it back.
  if (offlineHidden) return null;

  return (
    <View
      accessibilityRole="alert"
      style={[styles.bar, styles.row, { backgroundColor: palette.warningSoft, borderBottomColor: palette.border }]}
    >
      {/* As wide as the X, so the text stays centred. */}
      <View style={styles.close} />
      <Text style={[styles.text, styles.grow, { color: palette.warning }]}>
        {isForcedOffline ? t('offline.pinnedBanner') : t('offline.banner')}
      </Text>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={t('offline.hide')}
        onPress={onHideOffline}
        hitSlop={8}
        style={({ hovered }: any) => [styles.close, hovered && { backgroundColor: palette.surface }]}
      >
        <Text style={[styles.closeMark, { color: palette.warning }]}>✕</Text>
      </Pressable>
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
  row: {
    flexDirection: 'row',
    gap: spacing.sm,
    paddingHorizontal: spacing.sm,
  },
  grow: { flex: 1 },
  close: {
    width: 26,
    height: 26,
    borderRadius: radius.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  closeMark: { fontSize: 13, fontWeight: '700' },
});
