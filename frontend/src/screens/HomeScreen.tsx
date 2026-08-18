import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { listDecks } from '../api/decks';
import { ApiError } from '../api/client';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { DeckMeta } from '../types';

const FEATURES = [
  {
    title: 'Word → meaning',
    body: 'Read the Japanese word with its furigana and pick the right translation out of four.',
  },
  {
    title: 'Furigana on demand',
    body: 'Readings are parsed from the deck data, so you can hide them and test yourself harder.',
  },
  {
    title: 'Works everywhere',
    body: 'The same React Native code runs in your browser and on your phone.',
  },
];

export default function HomeScreen() {
  const { palette } = useTheme();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user, isAuthenticated, isGuest } = useAuth();

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listDecks(controller.signal)
      .then(setDecks)
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : 'Could not load the deck list.');
      });
    return () => controller.abort();
  }, []);

  const deck = decks?.[0] ?? null;
  const canStart = isAuthenticated || isGuest;

  const startPractice = () => {
    if (!canStart) {
      navigate('login', { redirectTo: 'quiz' });
      return;
    }
    navigate('quiz', { deckId: deck?.id });
  };

  return (
    <Screen>
      <Card>
        <View style={styles.hero}>
          <Text style={[styles.eyebrow, { color: palette.primary }]}>
            {isAuthenticated ? `Welcome back, ${user?.display_name}` : 'Japanese vocabulary trainer'}
          </Text>
          <Text style={[styles.title, { color: palette.text, fontSize: isWide ? 40 : 30 }]}>
            Learn the words behind the kanji
          </Text>
          <Text style={[styles.subtitle, { color: palette.textMuted }]}>
            Kantanji drills the vocabulary from your kanji deck: it shows a word (tango) and you
            choose its meaning (imi). Short rounds, immediate feedback.
          </Text>

          <View style={[styles.actions, !isWide && styles.actionsStacked]}>
            <Button
              label={canStart ? 'Start a test' : 'Sign in to start'}
              onPress={startPractice}
              fullWidth={!isWide}
            />
            {!isAuthenticated ? (
              <Button
                label="Sign in"
                variant="secondary"
                onPress={() => navigate('login')}
                fullWidth={!isWide}
              />
            ) : null}
          </View>
        </View>
      </Card>

      {error ? <Banner tone="error">{error}</Banner> : null}

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>Your decks</Text>
        {decks === null && !error ? (
          <ActivityIndicator color={palette.primary} />
        ) : (
          <View style={[styles.deckList, isWide && styles.rowWrap]}>
            {decks?.map((item) => (
              <Card key={item.id} style={isWide ? styles.deckCardWide : undefined}>
                <Text style={[styles.deckTitle, { color: palette.text }]}>{item.title}</Text>
                <View style={styles.statRow}>
                  <Stat label="kanji" value={item.kanji_count} />
                  <Stat label="words" value={item.vocab_count} />
                </View>
                <Button
                  label="Practise this deck"
                  variant="secondary"
                  onPress={() =>
                    canStart
                      ? navigate('quiz', { deckId: item.id })
                      : navigate('login', { redirectTo: 'quiz' })
                  }
                  style={styles.deckButton}
                />
              </Card>
            ))}
            {decks?.length === 0 ? (
              <Banner>No decks found. Add a JSON deck to the backend’s data/decks folder.</Banner>
            ) : null}
          </View>
        )}
      </View>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>How it works</Text>
        <View style={[styles.deckList, isWide && styles.rowWrap]}>
          {FEATURES.map((feature) => (
            <Card
              key={feature.title}
              style={[styles.featureCard, isWide ? styles.featureCardWide : {}]}
            >
              <Text style={[styles.featureTitle, { color: palette.text }]}>{feature.title}</Text>
              <Text style={[styles.featureBody, { color: palette.textMuted }]}>{feature.body}</Text>
            </Card>
          ))}
        </View>
      </View>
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
  section: {
    gap: spacing.lg,
  },
  sectionTitle: {
    fontSize: 20,
    fontWeight: '700',
  },
  deckList: {
    gap: spacing.lg,
  },
  rowWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
  },
  deckCardWide: {
    flexGrow: 1,
    flexBasis: 320,
  },
  deckTitle: {
    fontSize: 20,
    fontWeight: '700',
    marginBottom: spacing.lg,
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
  deckButton: {
    marginTop: spacing.lg,
  },
  featureCard: {
    gap: spacing.sm,
  },
  featureCardWide: {
    flexGrow: 1,
    flexBasis: 240,
  },
  featureTitle: {
    fontSize: 16,
    fontWeight: '700',
  },
  featureBody: {
    fontSize: 14,
    lineHeight: 21,
  },
});
