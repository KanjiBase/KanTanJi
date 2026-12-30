import React from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { API_ORIGIN } from '../config/env';

import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useNetwork } from '../context/NetworkContext';
import { useResponsive } from '../hooks/useResponsive';
import { LANGUAGES, useI18n, type Language, type TranslationKey } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { menuGroups, menuRouteOf, needsConnection, type RouteName } from '../navigation/routes';
import { radius, spacing, useTheme } from '../theme';
import OptionRow from './OptionRow';

export const SIDEBAR_WIDTH = 248;

/**
 * Places outside the app, opened in a new tab (in the browser on a phone).
 * KanjiBase's own pages are served by this app's backend, under `/db/`.
 */
const GO_TO: { labelKey: TranslationKey; url: () => string }[] = [
  { labelKey: 'nav.originalMaterials', url: () => 'https://kanjibase.github.io/KanTanJi/' },
  { labelKey: 'nav.kanjibase', url: () => `${API_ORIGIN}/db/` },
];

type Props = {
  open: boolean;
  onClose: () => void;
};

/**
 * The app's navigation.
 *
 * One component serves two layouts, because the entries are identical and only
 * the placement differs:
 *
 * - **Wide window** — docked as a column the content sits beside, so it can be
 *   left open while you work.
 * - **Phone** — an overlay above the content with a backdrop, closing as soon as
 *   you pick something. Absolute positioning takes it out of the flex row, so
 *   the page underneath keeps its full width and does not reflow when the
 *   drawer opens.
 */
export default function AppSidebar({ open, onClose }: Props) {
  const { palette } = useTheme();
  const { t, language, setLanguage } = useI18n();
  const { isCompact } = useResponsive();
  const { route, navigate } = useNavigation();
  const { user } = useAuth();
  const { isOnline } = useNetwork();
  const { focused } = useFocus();

  if (!open) return null;

  const floating = isCompact;
  const groups = menuGroups(user?.role ?? null);

  const go = (name: RouteName) => {
    navigate(name);
    // A drawer that stays open over the page it just opened is only in the way.
    if (floating) onClose();
  };

  return (
    <>
      {floating ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t('nav.closeMenu')}
          onPress={onClose}
          style={[styles.backdrop, { backgroundColor: palette.overlay }]}
        />
      ) : null}

      <View
        style={[
          styles.panel,
          floating && styles.floating,
          {
            width: SIDEBAR_WIDTH,
            backgroundColor: palette.surface,
            borderRightColor: palette.border,
          },
        ]}
      >
        <ScrollView contentContainerStyle={styles.scroll}>
          {groups.map((group) => (
            <View key={group.titleKey} style={styles.group}>
              <Text style={[styles.groupTitle, { color: palette.textMuted }]}>
                {t(group.titleKey)}
              </Text>
              {group.items.map(({ route: name, labelKey }) => {
                const active = menuRouteOf(route.name, route.params) === name;
                // Kept visible but inert offline, so the menu does not reshuffle
                // every time the connection wobbles.
                const unavailable = needsConnection(name) && !isOnline;
                return (
                  <Pressable
                    key={name}
                    accessibilityRole="link"
                    accessibilityState={{ disabled: unavailable, selected: active }}
                    disabled={unavailable}
                    onPress={() => go(name)}
                    style={({ hovered }: any) => [
                      styles.item,
                      {
                        backgroundColor: active
                          ? palette.primarySoft
                          : hovered && !unavailable
                            ? palette.surfaceAlt
                            : 'transparent',
                        opacity: unavailable ? 0.4 : 1,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.itemLabel,
                        { color: active ? palette.primary : palette.text },
                      ]}
                      numberOfLines={1}
                    >
                      {t(labelKey)}
                    </Text>
                    {name === 'classes' && focused ? (
                      <Text style={[styles.entered, { color: palette.textMuted }]} numberOfLines={1}>
                        {focused.name}
                      </Text>
                    ) : null}
                  </Pressable>
                );
              })}
            </View>
          ))}

          {/* Pushed to the bottom: links out, then the language. */}
          <View style={styles.footer}>
            <View style={styles.group}>
              <Text style={[styles.groupTitle, { color: palette.textMuted }]}>{t('nav.groupGoTo')}</Text>
              {GO_TO.map(({ labelKey, url }) => (
                <Pressable
                  key={labelKey}
                  accessibilityRole="link"
                  accessibilityHint={t('nav.opensNewTab')}
                  onPress={() => void Linking.openURL(url())}
                  style={({ hovered }: any) => [
                    styles.item,
                    styles.external,
                    { backgroundColor: hovered ? palette.surfaceAlt : 'transparent' },
                  ]}
                >
                  <Text style={[styles.itemLabel, { color: palette.text }]} numberOfLines={1}>
                    {t(labelKey)}
                  </Text>
                  <Text style={[styles.itemLabel, { color: palette.textMuted }]}>↗</Text>
                </Pressable>
              ))}
            </View>
            <View style={styles.group}>
              <Text style={[styles.groupTitle, { color: palette.textMuted }]}>{t('settings.language')}</Text>
              <View style={styles.language}>
                <OptionRow<Language>
                  size="sm"
                  selected={language}
                  onSelect={setLanguage}
                  choices={LANGUAGES.map((item) => ({ value: item.code, label: t(item.labelKey) }))}
                />
              </View>
            </View>
          </View>
        </ScrollView>
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    zIndex: 1,
  },
  panel: {
    borderRightWidth: 1,
  },
  floating: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    left: 0,
    // Above the backdrop, which is the previous sibling.
    zIndex: 2,
  },
  scroll: {
    // Tall enough to fill the panel, so the footer can sit at its bottom.
    flexGrow: 1,
    paddingVertical: spacing.lg,
    paddingHorizontal: spacing.md,
    gap: spacing.xl,
  },
  footer: {
    marginTop: 'auto',
    gap: spacing.xl,
  },
  external: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: spacing.sm,
  },
  language: {
    paddingHorizontal: spacing.md,
  },
  group: {
    gap: 2,
  },
  groupTitle: {
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 0.8,
    textTransform: 'uppercase',
    paddingHorizontal: spacing.md,
    paddingBottom: spacing.xs,
  },
  item: {
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.md,
    borderRadius: radius.md,
  },
  entered: { fontSize: 13, marginTop: 2 },
  itemLabel: {
    fontSize: 15,
    fontWeight: '600',
  },
});
