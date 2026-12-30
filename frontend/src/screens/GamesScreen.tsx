import React from 'react';
import { Platform, StyleSheet, Text, View } from 'react-native';

import Button from '../components/Button';
import Card from '../components/Card';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';

/** Served by KanTanJi itself, so the game finds this page's sign-in on the same origin (docs/ext-api.md). */
const YASHIRO_WEB_PATH = '/games/yashiro/';

/** Games that play with the learner's own words, and how to start each. */
export default function GamesScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const isWeb = Platform.OS === 'web';

  return (
    <Screen>
      <PageHeader title={t('games.title')} subtitle={t('games.subtitle')} />

      <Card>
        <View style={styles.game}>
          <View style={styles.heading}>
            <View style={[styles.emblem, { backgroundColor: palette.primarySoft }]}>
              <Text style={[styles.emblemGlyph, { color: palette.primary }]} accessibilityElementsHidden importantForAccessibility="no">
                社
              </Text>
            </View>
            <View style={styles.headingText}>
              <Text style={[styles.name, { color: palette.text }]}>{t('games.yashiro.name')}</Text>
              <Text style={[styles.kind, { color: palette.textMuted }]}>{t('games.yashiro.kind')}</Text>
            </View>
          </View>
          <Text style={[styles.body, { color: palette.text }]}>{t('games.yashiro.description')}</Text>

          {isWeb ? (
            <View style={styles.way}>
              <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('games.inBrowser')}</Text>
              <Text style={[styles.body, { color: palette.textMuted }]}>{t('games.inBrowserHint')}</Text>
              <View style={styles.actions}>
                <Button
                  label={t('games.play')}
                  online
                  onPress={() => window.location.assign(YASHIRO_WEB_PATH)}
                />
              </View>
            </View>
          ) : null}

          <View style={[styles.way, isWeb && { borderTopColor: palette.border, ...styles.wayDivided }]}>
            <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('games.onAndroid')}</Text>
            <Text style={[styles.body, { color: palette.textMuted }]}>{t('games.onAndroidHint')}</Text>
            <View style={styles.actions}>
              <Button label={t('games.openSettings')} variant="secondary" onPress={() => navigate('settings')} />
            </View>
          </View>
        </View>
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  game: { gap: spacing.lg },
  heading: { flexDirection: 'row', alignItems: 'center', gap: spacing.lg },
  emblem: { width: 64, height: 64, borderRadius: radius.lg, alignItems: 'center', justifyContent: 'center' },
  emblemGlyph: { fontSize: 36, fontWeight: '700' },
  headingText: { flex: 1, gap: 2 },
  name: { fontSize: 22, fontWeight: '800' },
  kind: { fontSize: 14 },
  body: { fontSize: 15, lineHeight: 22 },
  way: { gap: spacing.sm },
  wayDivided: { borderTopWidth: StyleSheet.hairlineWidth, paddingTop: spacing.lg },
  subheading: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, marginTop: spacing.xs },
});
