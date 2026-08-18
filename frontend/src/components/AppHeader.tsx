import React from 'react';
import { Platform, Pressable, StatusBar, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useResponsive } from '../hooks/useResponsive';
import { useNavigation } from '../navigation/NavigationContext';
import { MENU_ROUTES, ROUTES, type RouteName } from '../navigation/routes';
import { CONTENT_MAX_WIDTH, radius, spacing, useTheme } from '../theme';
import BambooBadge from './Bamboo';

const androidStatusBarHeight = Platform.OS === 'android' ? StatusBar.currentHeight ?? 0 : 0;

export default function AppHeader() {
  const { palette } = useTheme();
  const { isCompact } = useResponsive();
  const { route, navigate } = useNavigation();
  const { user, isAuthenticated, isGuest, logout } = useAuth();
  const { garden, bamboo } = useGarden();

  const handleNavigate = (name: RouteName) => navigate(name);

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
        <Pressable onPress={() => handleNavigate('home')} accessibilityRole="link">
          <View style={styles.brand}>
            <Text style={[styles.brandMark, { color: palette.primary }]}>簡</Text>
            <Text style={[styles.brandText, { color: palette.text }]}>Kantanji</Text>
          </View>
        </Pressable>

        <View style={styles.nav}>
          {MENU_ROUTES.map((name) => {
            const active = route.name === name;
            return (
              <Pressable
                key={name}
                accessibilityRole="link"
                onPress={() => handleNavigate(name)}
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
                  {ROUTES[name].title}
                </Text>
              </Pressable>
            );
          })}

          {/* The wallet is only meaningful once the garden has loaded. */}
          {isAuthenticated && garden ? (
            <Pressable onPress={() => handleNavigate('garden')} accessibilityRole="link">
              <BambooBadge amount={bamboo} />
            </Pressable>
          ) : null}

          {isAuthenticated ? (
            <Pressable accessibilityRole="button" onPress={logout} style={styles.navItem}>
              <Text style={[styles.navLabel, { color: palette.textMuted }]}>
                {isCompact ? 'Sign out' : `${user?.display_name} · Sign out`}
              </Text>
            </Pressable>
          ) : (
            <Pressable
              accessibilityRole="button"
              onPress={() => handleNavigate('login')}
              style={[styles.navItem, styles.signIn, { backgroundColor: palette.primary }]}
            >
              <Text style={[styles.navLabel, { color: palette.primaryText }]}>
                {isGuest && !isCompact ? 'Sign in to save progress' : 'Sign in'}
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
  brandMark: {
    fontSize: 24,
    fontWeight: '700',
  },
  brandText: {
    fontSize: 19,
    fontWeight: '700',
    letterSpacing: -0.3,
  },
  nav: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    flexShrink: 1,
    flexWrap: 'wrap',
  },
  navItem: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radius.pill,
  },
  signIn: {
    paddingHorizontal: spacing.lg,
  },
  navLabel: {
    fontSize: 14,
    fontWeight: '600',
  },
});
