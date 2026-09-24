import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import Banner from '../components/Banner';
import Card from '../components/Card';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { LANGUAGES, useI18n, type Language } from '../i18n';
import {
  THEMES,
  THEME_NAMES,
  spacing,
  useAppTheme,
  useTheme,
  type ColorMode,
  type ThemeName,
} from '../theme';

const MODES: { value: ColorMode; labelKey: 'settings.mode.system' | 'settings.mode.light' | 'settings.mode.dark' }[] = [
  { value: 'system', labelKey: 'settings.mode.system' },
  { value: 'light', labelKey: 'settings.mode.light' },
  { value: 'dark', labelKey: 'settings.mode.dark' },
];

export default function SettingsScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { language, setLanguage } = useI18n();
  const { mode, setMode, themeName, setThemeName } = useAppTheme();
  const { user } = useAuth();

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('settings.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('settings.subtitle')}</Text>
      </View>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('settings.language')}
          </Text>
          <OptionRow<Language>
            selected={language}
            onSelect={setLanguage}
            choices={LANGUAGES.map((item) => ({ value: item.code, label: t(item.labelKey) }))}
          />
        </View>
      </Card>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('settings.appearance')}
          </Text>
          <OptionRow<ColorMode>
            selected={mode}
            onSelect={setMode}
            choices={MODES.map((item) => ({ value: item.value, label: t(item.labelKey) }))}
          />

          <Text style={[styles.subheading, { color: palette.textMuted }]}>
            {t('settings.colourTheme')}
          </Text>
          <OptionRow<ThemeName>
            selected={themeName}
            onSelect={setThemeName}
            choices={THEME_NAMES.map((name) => ({
              value: name,
              label: t(THEMES[name].labelKey as never),
              swatch: THEMES[name].swatch,
            }))}
          />
        </View>
      </Card>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('settings.account')}
          </Text>
          {user ? (
            <>
              <Text style={[styles.muted, { color: palette.textMuted }]}>
                {t('settings.signedInAs', { name: user.display_name })}
              </Text>
              <View style={[styles.roleChip, { backgroundColor: palette.primarySoft }]}>
                <Text style={[styles.roleText, { color: palette.primary }]}>
                  {t(`settings.role.${user.role}` as never)}
                </Text>
              </View>
            </>
          ) : (
            <Banner>{t('settings.notSignedIn')}</Banner>
          )}
        </View>
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  section: { gap: spacing.lg },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  subheading: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  muted: { fontSize: 15, lineHeight: 22 },
  roleChip: {
    alignSelf: 'flex-start',
    borderRadius: 999,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
  },
  roleText: { fontSize: 13, fontWeight: '700' },
});
