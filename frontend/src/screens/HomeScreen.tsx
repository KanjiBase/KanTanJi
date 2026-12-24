import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Screen from '../components/Screen';
import TodayCard from '../components/TodayCard';
import WordPairings from '../components/WordPairings';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useToday } from '../hooks/useToday';
import { useResponsive } from '../hooks/useResponsive';
import { useWordPairings } from '../hooks/useWordPairings';
import { useI18n, type TranslationKey } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { needsConnection, type RouteName } from '../navigation/routes';
import { spacing, useTheme } from '../theme';
import { canTeach } from '../types';

/** Read only when shown: a visitor has no decks to deal from. */
function Today() {
  return <TodayCard practice={useToday()} />;
}

/** Shown only when there is something to decide. */
function Suggested() {
  const { words, refresh } = useWordPairings();
  return <WordPairings words={words} refresh={refresh} />;
}

/**
 * The landing page.
 *
 * Today's set leads it. The deck list and the other sets live on the
 * Practise page. What is left is a welcome and a short tour of the parts of the app, so a first-time visitor knows what is here
 * without reading the sidebar top to bottom.
 */
export default function HomeScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user, isAuthenticated, isGuest } = useAuth();
  const { garden, bamboo } = useGarden();
  const { isOnline } = useNetwork();
  const teacher = canTeach(user);

  const canPractise = isAuthenticated || isGuest;

  return (
    <Screen>
      {canPractise ? <Today /> : null}
      {isAuthenticated ? <Suggested /> : null}
      <Card>
        <View style={styles.hero}>
          <Text style={[styles.eyebrow, { color: palette.primary }]}>
            {isAuthenticated
              ? t('home.welcomeBack', { name: user?.display_name ?? '' })
              : t('home.eyebrow')}
          </Text>
          <Text style={[styles.title, { color: palette.text, fontSize: isWide ? 40 : 30 }]}>
            {t('home.title')}
          </Text>
          <Text style={[styles.subtitle, { color: palette.textMuted }]}>{t('home.subtitle')}</Text>

          <View style={[styles.actions, !isWide && styles.actionsStacked]}>
            <Button
              label={canPractise ? t('home.openPractice') : t('home.signInToStart')}
              onPress={() =>
                canPractise ? navigate('decks') : navigate('login', { redirectTo: 'decks' })
              }
              fullWidth={!isWide}
            />
            {isAuthenticated && garden && isOnline ? (
              <Button
                label={t('home.openGarden')}
                variant="secondary"
                onPress={() => navigate('garden')}
                fullWidth={!isWide}
              />
            ) : !isAuthenticated ? (
              <Button
                label={t('nav.signIn')}
                variant="secondary"
                onPress={() => navigate('login')}
                fullWidth={!isWide}
              />
            ) : null}
          </View>

          {isAuthenticated && garden ? (
            <View style={styles.walletRow}>
              <Text style={[styles.walletLabel, { color: palette.textMuted }]}>
                {t('home.bambooBalance')}
              </Text>
              <BambooBadge amount={bamboo} />
            </View>
          ) : null}
        </View>
      </Card>

      <View style={[styles.list, isWide && styles.rowWrap]}>
        {/* <Feature
          route="reader"
          titleKey="home.readerTitle"
          bodyKey="home.readerBody"
          actionKey="home.openReader"
        /> */}
        <Feature
          route="deckEditor"
          titleKey="home.builderTitle"
          bodyKey="home.builderBody"
          actionKey="home.openBuilder"
          needsAccount
        />
        <Feature
          route="import"
          titleKey="home.importTitle"
          bodyKey="home.importBody"
          actionKey="home.openImport"
          needsAccount
        />
        <Feature
          route="classes"
          titleKey="home.classesTitle"
          bodyKey={teacher ? 'home.classesBodyTeacher' : 'home.classesBodyStudent'}
          actionKey="home.openClasses"
          needsAccount
        />
        <Feature
          route="garden"
          titleKey="home.gardenTitle"
          bodyKey="home.gardenBody"
          actionKey="home.openGarden"
          needsAccount
          signInKey="home.gardenSignIn"
        />
        <Feature
          route="cards"
          titleKey="home.cardsTitle"
          bodyKey="home.cardsBody"
          actionKey="home.openCards"
          needsAccount
        />
      </View>
    </Screen>
  );
}

type FeatureProps = {
  route: RouteName;
  titleKey: TranslationKey;
  bodyKey: TranslationKey;
  actionKey: TranslationKey;
  /** Shows a sign-in prompt instead of the button for a guest. */
  needsAccount?: boolean;
  signInKey?: TranslationKey;
};

/**
 * One tour card. The reason it reads the route table rather than taking flags is
 * that `requiresOnline` already lives there — so a card can never disagree with
 * what the navigator will actually allow.
 */
function Feature({
  route,
  titleKey,
  bodyKey,
  actionKey,
  needsAccount = false,
  signInKey = 'home.builderSignIn',
}: FeatureProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { isAuthenticated } = useAuth();
  const { isOnline } = useNetwork();

  const blockedOffline = needsConnection(route) && !isOnline;

  return (
    <Card style={isWide ? styles.halfCard : undefined}>
      <View style={styles.featureBody}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t(titleKey)}</Text>
        <Text style={[styles.featureText, { color: palette.textMuted }]}>{t(bodyKey)}</Text>
        {needsAccount && !isAuthenticated ? (
          <Banner>{t(signInKey)}</Banner>
        ) : blockedOffline ? (
          <Banner>{t('offline.needsConnection')}</Banner>
        ) : (
          <Button label={t(actionKey)} variant="secondary" onPress={() => navigate(route)} />
        )}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  hero: {
    gap: spacing.md,
  },
  eyebrow: {
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 1,
    textTransform: 'uppercase',
  },
  title: {
    fontWeight: '800',
    letterSpacing: -0.8,
  },
  subtitle: {
    fontSize: 16,
    lineHeight: 24,
    maxWidth: 560,
  },
  actions: {
    flexDirection: 'row',
    gap: spacing.md,
    marginTop: spacing.sm,
  },
  actionsStacked: {
    flexDirection: 'column',
  },
  walletRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginTop: spacing.sm,
    flexWrap: 'wrap',
  },
  walletLabel: {
    fontSize: 14,
  },
  sectionTitle: {
    fontSize: 20,
    fontWeight: '700',
  },
  list: {
    gap: spacing.lg,
  },
  rowWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
  },
  halfCard: {
    flexGrow: 1,
    flexBasis: 320,
  },
  featureBody: {
    gap: spacing.md,
  },
  featureText: {
    fontSize: 14,
    lineHeight: 21,
  },
});
