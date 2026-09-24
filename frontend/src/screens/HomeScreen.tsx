import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import { listModes } from '../api/quiz';
import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import { canTeach, type DeckMeta, type QuizMode } from '../types';

/** Illustrates each exercise on the mode cards. */
const MODE_HINTS: Record<string, string> = {
  tango_to_imi: '一年生 → “student prvního ročníku”',
  tango_to_reading: '一年生 → いちねんせい',
};

export default function HomeScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user, isAuthenticated, isGuest } = useAuth();
  const { garden, bamboo } = useGarden();
  const teacher = canTeach(user);

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [modes, setModes] = useState<QuizMode[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([listDecks(controller.signal), listModes(controller.signal)])
      .then(([deckList, modeList]) => {
        setDecks(deckList);
        setModes(modeList);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : 'Could not reach the backend.');
        // (network-level message; the backend already localises its own errors)
      });
    return () => controller.abort();
  }, []);

  const deck = decks?.[0] ?? null;
  const canStart = isAuthenticated || isGuest;

  const startPractice = (mode?: string) => {
    if (!canStart) {
      navigate('login', { redirectTo: 'quiz' });
      return;
    }
    navigate('quiz', { deckId: deck?.id, mode });
  };

  return (
    <Screen>
      <Card>
        <View style={styles.hero}>
          <Text style={[styles.eyebrow, { color: palette.primary }]}>
            {isAuthenticated ? t('home.welcomeBack', { name: user?.display_name ?? '' }) : t('home.eyebrow')}
          </Text>
          <Text style={[styles.title, { color: palette.text, fontSize: isWide ? 40 : 30 }]}>
            {t('home.title')}
          </Text>
          <Text style={[styles.subtitle, { color: palette.textMuted }]}>
            {t('home.subtitle')}
          </Text>

          <View style={[styles.actions, !isWide && styles.actionsStacked]}>
            <Button
              label={canStart ? t('home.startTest') : t('home.signInToStart')}
              onPress={() => startPractice()}
              fullWidth={!isWide}
            />
            {isAuthenticated && garden ? (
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

      {error ? <Banner tone="error">{error}</Banner> : null}

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('home.practiceModes')}</Text>
        <View style={[styles.list, isWide && styles.rowWrap]}>
          {modes.map((mode) => (
            <Card key={mode.key} style={isWide ? styles.halfCard : undefined}>
              <View style={styles.modeBody}>
                <Text style={[styles.modeTitle, { color: palette.text }]}>{mode.label}</Text>
                <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
                  {mode.description}
                </Text>
                {MODE_HINTS[mode.key] ? (
                  <View style={[styles.example, { backgroundColor: palette.surfaceAlt }]}>
                    <Text style={[styles.exampleText, { color: palette.textMuted }]}>
                      {MODE_HINTS[mode.key]}
                    </Text>
                  </View>
                ) : null}
                <Button
                  label={mode.answer_type === 'text' ? t('home.typeReadings') : t('home.pickMeanings')}
                  variant="secondary"
                  onPress={() => startPractice(mode.key)}
                />
              </View>
            </Card>
          ))}
          {modes.length === 0 && !error ? <ActivityIndicator color={palette.primary} /> : null}
        </View>
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('home.decks')}</Text>
        {decks === null && !error ? (
          <ActivityIndicator color={palette.primary} />
        ) : (
          <View style={[styles.list, isWide && styles.rowWrap]}>
            {decks?.map((item) => (
              <Card key={item.id} style={isWide ? styles.halfCard : undefined}>
                <View style={styles.deckHead}>
                  <Text style={[styles.deckTitle, { color: palette.text }]}>{item.title}</Text>
                  {item.is_custom ? (
                    <View style={[styles.tag, { backgroundColor: palette.primarySoft }]}>
                      <Text style={[styles.tagText, { color: palette.primary }]}>{t('home.yours')}</Text>
                    </View>
                  ) : null}
                </View>
                <View style={styles.statRow}>
                  <Stat label={t('common.kanji')} value={item.kanji_count} />
                  <Stat label={t('common.words')} value={item.vocab_count} />
                </View>
                <View style={styles.deckActions}>
                  <Button
                    label={t('home.practiseDeck')}
                    variant="secondary"
                    onPress={() =>
                      canStart
                        ? navigate('quiz', { deckId: item.id })
                        : navigate('login', { redirectTo: 'quiz' })
                    }
                  />
                  {item.is_custom ? (
                    <Button
                      label={t('common.edit')}
                      variant="ghost"
                      onPress={() => navigate('decks', { editDeckId: item.id })}
                    />
                  ) : null}
                </View>
              </Card>
            ))}
            {decks?.length === 0 ? <Banner>{t('home.noDecks')}</Banner> : null}
          </View>
        )}
      </View>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('home.readerTitle')}</Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            {t('home.readerBody')}
          </Text>
          <Button label={t('home.openReader')} variant="secondary" onPress={() => navigate('reader')} />
        </View>
      </Card>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('home.builderTitle')}</Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            {t('home.builderBody')}
          </Text>
          {isAuthenticated ? (
            <Button label={t('home.openBuilder')} onPress={() => navigate('decks')} />
          ) : (
            <Banner>{t('home.builderSignIn')}</Banner>
          )}
        </View>
      </Card>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('home.classesTitle')}
          </Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            {teacher ? t('home.classesBodyTeacher') : t('home.classesBodyStudent')}
          </Text>
          {isAuthenticated ? (
            <View style={styles.deckActions}>
              <Button label={t('home.openClasses')} onPress={() => navigate('classes')} />
              <Button
                label={t('home.openHomework')}
                variant="secondary"
                onPress={() => navigate('homework')}
              />
            </View>
          ) : (
            <Banner>{t('home.builderSignIn')}</Banner>
          )}
        </View>
      </Card>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('home.gardenTitle')}</Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            {t('home.gardenBody')}
          </Text>
          {isAuthenticated ? (
            <Button label={t('home.openGarden')} onPress={() => navigate('garden')} />
          ) : (
            <Banner>{t('home.gardenSignIn')}</Banner>
          )}
        </View>
      </Card>
    </Screen>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  const { palette } = useTheme();
  return (
    <View style={[styles.stat, { backgroundColor: palette.surfaceAlt }]}>
      <Text style={[styles.statValue, { color: palette.text }]}>{value}</Text>
      <Text style={[styles.statLabel, { color: palette.textMuted }]}>{label}</Text>
    </View>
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
  section: {
    gap: spacing.lg,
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
  modeBody: {
    gap: spacing.md,
  },
  modeTitle: {
    fontSize: 18,
    fontWeight: '700',
  },
  modeDescription: {
    fontSize: 14,
    lineHeight: 21,
  },
  example: {
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  exampleText: {
    fontSize: 15,
  },
  deckHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  deckTitle: {
    fontSize: 20,
    fontWeight: '700',
    flexShrink: 1,
  },
  tag: {
    borderRadius: radius.pill,
    paddingVertical: 2,
    paddingHorizontal: spacing.sm,
  },
  tagText: {
    fontSize: 11,
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  deckActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginTop: spacing.lg,
  },
  statRow: {
    flexDirection: 'row',
    gap: spacing.md,
  },
  stat: {
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    minWidth: 90,
  },
  statValue: {
    fontSize: 22,
    fontWeight: '700',
  },
  statLabel: {
    fontSize: 12,
    textTransform: 'uppercase',
    letterSpacing: 0.6,
  },
});
