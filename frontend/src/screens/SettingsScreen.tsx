import React, { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { LANGUAGES, useI18n, type Language } from '../i18n';
import { listSavedDecks, removeOfflineDeck, type SavedDeck } from '../offline/cache';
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

/** Bytes as a rough KB/MB figure — the exact number is not interesting here. */
function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export default function SettingsScreen() {
  const { palette } = useTheme();
  const { t, language, setLanguage } = useI18n();
  const { mode, setMode, themeName, setThemeName } = useAppTheme();
  const { user } = useAuth();
  const { isForcedOffline, setForcedOffline } = useNetwork();

  const [saved, setSaved] = useState<SavedDeck[]>([]);

  const refresh = useCallback(async () => setSaved(await listSavedDecks()), []);
  useEffect(() => {
    void refresh();
  }, [refresh]);

  const remove = async (deckId: string) => {
    await removeOfflineDeck(deckId);
    await refresh();
  };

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
            {t('offline.savedDecks')}
          </Text>
          {saved.length === 0 ? (
            <Banner>{t('offline.noSavedDecks')}</Banner>
          ) : (
            saved.map((deck) => (
              <View key={deck.id} style={styles.savedRow}>
                <View style={styles.savedText}>
                  <Text style={[styles.savedTitle, { color: palette.text }]}>{deck.title}</Text>
                  <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
                    {t('offline.savedOn', {
                      date: new Date(deck.savedAt).toLocaleDateString(
                        language === 'cs' ? 'cs-CZ' : 'en-GB',
                      ),
                      size: formatSize(deck.bytes),
                    })}
                  </Text>
                </View>
                <Button
                  label={t('offline.remove')}
                  variant="ghost"
                  onPress={() => remove(deck.id)}
                />
              </View>
            ))
          )}

          <Text style={[styles.subheading, { color: palette.textMuted }]}>
            {t('offline.pinTitle')}
          </Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('offline.pinDescription')}
          </Text>
          <OptionRow<'on' | 'off'>
            selected={isForcedOffline ? 'on' : 'off'}
            onSelect={(value) => setForcedOffline(value === 'on')}
            choices={[
              { value: 'off', label: t('offline.pinOff') },
              { value: 'on', label: t('offline.pinOn') },
            ]}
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
  savedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  savedText: { flexShrink: 1, gap: 2 },
  savedTitle: { fontSize: 16, fontWeight: '600' },
  savedMeta: { fontSize: 13 },
});
