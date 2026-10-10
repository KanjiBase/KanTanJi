import React, { useState } from 'react';
import { Platform, Pressable, StatusBar, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useAppTheme, useTheme } from '../theme';
import BambooBadge from './Bamboo';
import ConfirmDialog from './ConfirmDialog';

const androidStatusBarHeight = Platform.OS === 'android' ? StatusBar.currentHeight ?? 0 : 0;

type Props = {
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
};

/**
 * The top bar.
 *
 * Deliberately holds no page links: navigation lives in the sidebar, so the bar
 * stays the same height whatever the user's role, and practice is only ever
 * reached by choosing a deck.
 */
export default function AppHeader({ sidebarOpen, onToggleSidebar }: Props) {
  const { palette } = useTheme();
  const { isDark, toggleDark } = useAppTheme();
  const { t } = useI18n();
  const { isCompact } = useResponsive();
  const { navigate, reset } = useNavigation();
  const { user, isAuthenticated, isGuest, logout } = useAuth();
  const { garden, bamboo } = useGarden();

  const [confirmingSignOut, setConfirmingSignOut] = useState(false);

  return (
    <View
      style={[
        styles.bar,
        {
          backgroundColor: palette.surface,
          borderBottomColor: palette.border,
          paddingTop: spacing.md + androidStatusBarHeight,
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

          <Pressable onPress={() => navigate('home')} accessibilityRole="link">
            <View style={styles.brand}>
              <Text style={[styles.brandMark, { color: palette.primary }]}>簡</Text>
              <Text style={[styles.brandText, { color: palette.text }]}>Kantanji</Text>
            </View>
          </Pressable>
        </View>

        <View style={styles.right}>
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

          {isAuthenticated ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setConfirmingSignOut(true)}
              style={styles.navItem}
            >
              <Text style={[styles.navLabel, { color: palette.textMuted }]} numberOfLines={1}>
                {isCompact ? t('nav.signOut') : `${user?.display_name} · ${t('nav.signOut')}`}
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

      {/* Signing out also clears the offline decks, which is worth a question
          rather than a single mis-tap. */}
      <ConfirmDialog
        visible={confirmingSignOut}
        title={t('signOut.title')}
        message={t('signOut.body')}
        confirmLabel={t('nav.signOut')}
        destructive
        onCancel={() => setConfirmingSignOut(false)}
        onConfirm={() => {
          setConfirmingSignOut(false);
          void logout();
          // `reset`, not `navigate`: the history behind us is full of screens
          // that now need a sign-in, and going back to them would bounce.
          reset('home');
        }}
      />
    </View>
  );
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
  brandMark: { fontSize: 24, fontWeight: '700' },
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
