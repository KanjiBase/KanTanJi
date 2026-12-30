import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n, type TranslationKey } from '../i18n';
import { SLOW_SYNC_MS, syncBadge, type SyncBadge } from '../lib/syncBadge';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useAppTheme, useTheme } from '../theme';
import BambooBadge from './Bamboo';
import BrandMark from './BrandMark';
import Button from './Button';
import Dialog from './Dialog';
import OfflineIcon from './OfflineIcon';
import SignOutIcon from './SignOutIcon';

type Props = {
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
  /** The offline notice was closed; the bar shows an icon for it instead. */
  offlineHidden: boolean;
  onShowOffline: () => void;
};

/**
 * The top bar.
 *
 * Deliberately holds no page links: navigation lives in the sidebar, so the bar
 * stays the same height whatever the user's role, and practice is only ever
 * reached by choosing a deck.
 */
export default function AppHeader({ sidebarOpen, onToggleSidebar, offlineHidden, onShowOffline }: Props) {
  const { palette } = useTheme();
  const insets = useSafeAreaInsets();
  const { isDark, toggleDark } = useAppTheme();
  const { t } = useI18n();
  const { isCompact } = useResponsive();
  const { navigate, reset, hasUnsavedChanges } = useNavigation();
  const { user, isAuthenticated, isGuest, logout } = useAuth();
  const { garden, bamboo } = useGarden();
  const sync = useSync();
  const { isOnline } = useNetwork();

  const [confirmingSignOut, setConfirmingSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const signOut = () => {
    setConfirmingSignOut(false);
    void logout();
    // `reset`, not `navigate`: the history behind us is full of screens
    // that now need a sign-in, and going back to them would bounce. Forced:
    // the sign-out dialog already said unsaved changes go too.
    reset('home', { force: true });
  };

  // Hand in what is queued first, then sign out — but only if it all went:
  // anything still queued afterwards would be lost by signing out.
  const syncThenSignOut = async () => {
    setSigningOut(true);
    const report = await sync.syncNow();
    setSigningOut(false);
    if (report !== null) signOut();
  };

  //-- The sync indicator, only when something is wrong or slow (`lib/syncBadge.ts`).
  const slow = useSlowSync(sync.status === 'syncing');
  const badge = syncBadge({ ...sync, isOnline, syncingFor: slow ? SLOW_SYNC_MS : 0 });
  const syncLabel = badge ? t(BADGES[badge], { count: sync.pendingCount }) : null;

  return (
    <View
      style={[
        styles.bar,
        {
          backgroundColor: palette.surface,
          borderBottomColor: palette.border,
          paddingTop: spacing.md + insets.top,
        },
      ]}
    >
      <View style={styles.inner}>
        <View style={styles.left}>
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ expanded: sidebarOpen }}
            accessibilityLabel={sidebarOpen ? t('nav.closeMenu') : t('nav.openMenu')}
            onPress={onToggleSidebar}
            style={({ hovered }: any) => [
              styles.iconButton,
              { backgroundColor: hovered ? palette.primarySoft : palette.surfaceAlt },
            ]}
          >
            <Text style={[styles.icon, { color: palette.text }]}>☰</Text>
          </Pressable>

          <Pressable onPress={() => navigate('home')} accessibilityRole="link" accessibilityLabel="Kantanji">
            <View style={styles.brand}>
              <BrandMark height={28} />
              {/* On a phone the mark alone: the bar has little room to spare. */}
              {!isCompact ? <Text style={[styles.brandText, { color: palette.text }]}>KanTanJi</Text> : null}
            </View>
          </Pressable>
        </View>

        <View style={styles.right}>
          {/* Offline, with the notice under the bar closed: tapping opens it again. */}
          {!isOnline && offlineHidden ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('offline.show')}
              onPress={onShowOffline}
              style={[
                styles.iconButton,
                { backgroundColor: palette.warningSoft, borderWidth: 1, borderColor: palette.warning },
              ]}
            >
              <OfflineIcon color={palette.warning} gap={palette.warningSoft} />
            </Pressable>
          ) : null}


          {/* Shown only when there is something to say, so a synced app has a
              quiet header. Tapping it syncs now — the manual sync for when the
              policy keeps it from happening by itself on mobile data. */}
          {isAuthenticated && syncLabel ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('sync.syncNow')}
              onPress={() => (isOnline ? void sync.syncNow() : navigate('settings'))}
              style={[styles.syncPill, { backgroundColor: palette.primarySoft }]}
            >
              <Text style={[styles.syncText, { color: palette.primary }]} numberOfLines={1}>
                {syncLabel}
              </Text>
            </Pressable>
          ) : null}          
          
          <Pressable
            accessibilityRole="switch"
            accessibilityState={{ checked: isDark }}
            accessibilityLabel={t('settings.appearance')}
            onPress={toggleDark}
            style={[styles.iconButton, { backgroundColor: palette.surfaceAlt }]}
          >
            <Text style={styles.icon}>{isDark ? '☀️' : '🌙'}</Text>
          </Pressable>

          {isAuthenticated && garden ? (
            <Pressable onPress={() => navigate('garden')} accessibilityRole="link">
              <BambooBadge amount={bamboo} />
            </Pressable>
          ) : null}

          {isAuthenticated && isCompact ? (
            // On a phone, an icon: a door with 出 on it, and the way out.
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('nav.signOut')}
              onPress={() => setConfirmingSignOut(true)}
              style={({ hovered }: any) => [
                styles.iconButton,
                { backgroundColor: hovered ? palette.primarySoft : palette.surfaceAlt },
              ]}
            >
              <SignOutIcon color={palette.text} />
            </Pressable>
          ) : isAuthenticated ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setConfirmingSignOut(true)}
              style={styles.navItem}
            >
              <Text style={[styles.navLabel, { color: palette.textMuted }]} numberOfLines={1}>
                {`${user?.display_name} · ${t('nav.signOut')}`}
              </Text>
            </Pressable>
          ) : (
            <Pressable
              accessibilityRole="button"
              onPress={() => navigate('login')}
              style={[styles.navItem, styles.signIn, { backgroundColor: palette.primary }]}
            >
              <Text style={[styles.navLabel, { color: palette.primaryText }]}>
                {isGuest && !isCompact ? t('nav.signInToSave') : t('nav.signIn')}
              </Text>
            </Pressable>
          )}
        </View>
      </View>

      {/* Signing out deletes everything this account keeps on the device —
          and with it any practice not yet handed in — so it is worth a
          question rather than a single mis-tap. */}
      <Dialog
        visible={confirmingSignOut}
        title={t('signOut.title')}
        subtitle={[
          sync.pendingCount > 0
            ? t('signOut.bodyPending', { count: sync.pendingCount })
            : t('signOut.body'),
          hasUnsavedChanges ? t('signOut.unsaved') : '',
        ]
          .filter(Boolean)
          .join(' ')}
        onClose={() => setConfirmingSignOut(false)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setConfirmingSignOut(false)}
            />
            {sync.pendingCount > 0 && isOnline ? (
              <Button
                label={t('signOut.syncFirst')}
                loading={signingOut}
                onPress={() => void syncThenSignOut()}
              />
            ) : null}
            <Button
              label={sync.pendingCount > 0 ? t('signOut.discard') : t('nav.signOut')}
              variant={sync.pendingCount > 0 ? 'ghost' : 'primary'}
              onPress={signOut}
            />
          </>
        }
      />
    </View>
  );
}

const BADGES: Record<Exclude<SyncBadge, null>, TranslationKey> = {
  signIn: 'sync.badgeSignIn',
  failed: 'sync.badgeFailed',
  slow: 'sync.badgeSlow',
  pending: 'sync.badgePending',
};

/** Whether the sync running now has run for long: then the header says it is still going. */
function useSlowSync(syncing: boolean): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    setSlow(false);
    if (!syncing) return;
    const timer = setTimeout(() => setSlow(true), SLOW_SYNC_MS);
    return () => clearTimeout(timer);
  }, [syncing]);
  return slow;
}

const styles = StyleSheet.create({
  bar: {
    borderBottomWidth: 1,
    paddingBottom: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  inner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  left: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    flexShrink: 1,
  },
  brand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  brandText: { fontSize: 19, fontWeight: '700', letterSpacing: -0.3 },
  right: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    flexShrink: 1,
  },
  navItem: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radius.pill,
    flexShrink: 1,
  },
  signIn: { paddingHorizontal: spacing.lg },
  syncPill: {
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
    borderRadius: radius.pill,
    flexShrink: 1,
  },
  syncText: { fontSize: 13, fontWeight: '700' },
  navLabel: { fontSize: 14, fontWeight: '600' },
  iconButton: {
    width: 34,
    height: 34,
    borderRadius: radius.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  icon: { fontSize: 15 },
});
