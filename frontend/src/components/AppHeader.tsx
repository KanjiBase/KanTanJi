import React from 'react';
import { Platform, Pressable, ScrollView, StatusBar, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { ROUTES, menuRoutes, type RouteName } from '../navigation/routes';
import { CONTENT_MAX_WIDTH, radius, spacing, useAppTheme, useTheme } from '../theme';
import BambooBadge from './Bamboo';

const androidStatusBarHeight = Platform.OS === 'android' ? StatusBar.currentHeight ?? 0 : 0;

export default function AppHeader() {
  const { palette } = useTheme();
  const { isDark, toggleDark } = useAppTheme();
  const { t } = useI18n();
  const { isCompact } = useResponsive();
  const { route, navigate } = useNavigation();
  const { user, isAuthenticated, isGuest, logout } = useAuth();
  const { garden, bamboo } = useGarden();

  const items = menuRoutes(user?.role ?? null);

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
      <View style={[styles.inner, { maxWidth: CONTENT_MAX_WIDTH }]}>
        <Pressable onPress={() => navigate('home')} accessibilityRole="link">
          <View style={styles.brand}>
            <Text style={[styles.brandMark, { color: palette.primary }]}>簡</Text>
            <Text style={[styles.brandText, { color: palette.text }]}>Kantanji</Text>
          </View>
        </Pressable>

        {/* The menu grows with the user's role, so it scrolls on a phone
            rather than wrapping into several rows. */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.nav}
          style={styles.navScroll}
        >
          {items.map((name: RouteName) => {
            const active = route.name === name;
            return (
              <Pressable
                key={name}
                accessibilityRole="link"
                onPress={() => navigate(name)}
                style={({ hovered }: any) => [
                  styles.navItem,
                  {
                    backgroundColor: active
                      ? palette.primarySoft
                      : hovered
                        ? palette.surfaceAlt
                        : 'transparent',
                  },
                ]}
              >
                <Text
                  style={[
                    styles.navLabel,
                    { color: active ? palette.primary : palette.textMuted },
                  ]}
                >
                  {t(ROUTES[name].titleKey!)}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>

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
            <Pressable accessibilityRole="button" onPress={logout} style={styles.navItem}>
              <Text style={[styles.navLabel, { color: palette.textMuted }]}>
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
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    borderBottomWidth: 1,
    paddingBottom: spacing.md,
    paddingHorizontal: spacing.lg,
    alignItems: 'center',
  },
  inner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    flexWrap: 'wrap',
  },
  brand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  brandMark: { fontSize: 24, fontWeight: '700' },
  brandText: { fontSize: 19, fontWeight: '700', letterSpacing: -0.3 },
  navScroll: { flexGrow: 1, flexShrink: 1 },
  nav: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },
  right: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  navItem: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radius.pill,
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
