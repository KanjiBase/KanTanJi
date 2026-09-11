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
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { DeckMeta, QuizMode } from '../types';

/** Illustrates each exercise on the mode cards. */
const MODE_HINTS: Record<string, string> = {
  tango_to_imi: '一年生 → “student prvního ročníku”',
  tango_to_reading: '一年生 → いちねんせい',
};

export default function HomeScreen() {
  const { palette } = useTheme();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user, isAuthenticated, isGuest } = useAuth();
  const { garden, bamboo } = useGarden();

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
            {isAuthenticated ? `Welcome back, ${user?.display_name}` : 'Japanese vocabulary trainer'}
          </Text>
          <Text style={[styles.title, { color: palette.text, fontSize: isWide ? 40 : 30 }]}>
            Learn the words behind the kanji
          </Text>
          <Text style={[styles.subtitle, { color: palette.textMuted }]}>
            Practise the vocabulary from your kanji deck, then spend the bamboo you earn on a
            garden of your own.
          </Text>

          <View style={[styles.actions, !isWide && styles.actionsStacked]}>
            <Button
              label={canStart ? 'Start a test' : 'Sign in to start'}
              onPress={() => startPractice()}
              fullWidth={!isWide}
            />
            {isAuthenticated && garden ? (
              <Button
                label="Open garden"
                variant="secondary"
                onPress={() => navigate('garden')}
                fullWidth={!isWide}
              />
            ) : !isAuthenticated ? (
              <Button
                label="Sign in"
                variant="secondary"
                onPress={() => navigate('login')}
                fullWidth={!isWide}
              />
            ) : null}
          </View>

          {isAuthenticated && garden ? (
            <View style={styles.walletRow}>
              <Text style={[styles.walletLabel, { color: palette.textMuted }]}>
                Your bamboo balance
              </Text>
              <BambooBadge amount={bamboo} />
            </View>
          ) : null}
        </View>
      </Card>

      {error ? <Banner tone="error">{error}</Banner> : null}

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>Practice modes</Text>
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
                  label={mode.answer_type === 'text' ? 'Type the readings' : 'Pick the meanings'}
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
        <Text style={[styles.sectionTitle, { color: palette.text }]}>Decks</Text>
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
                      <Text style={[styles.tagText, { color: palette.primary }]}>yours</Text>
                    </View>
                  ) : null}
                </View>
                <View style={styles.statRow}>
                  <Stat label="kanji" value={item.kanji_count} />
                  <Stat label="words" value={item.vocab_count} />
                </View>
                <View style={styles.deckActions}>
                  <Button
                    label="Practise this deck"
                    variant="secondary"
                    onPress={() =>
                      canStart
                        ? navigate('quiz', { deckId: item.id })
                        : navigate('login', { redirectTo: 'quiz' })
                    }
                  />
                  {item.is_custom ? (
                    <Button
                      label="Edit"
                      variant="ghost"
                      onPress={() => navigate('decks', { editDeckId: item.id })}
                    />
                  ) : null}
                </View>
              </Card>
            ))}
            {decks?.length === 0 ? (
              <Banner>No decks found. Add a JSON deck to the backend’s data/decks folder.</Banner>
            ) : null}
          </View>
        )}
      </View>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>Read anything</Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            Paste any Japanese text into the reader. Every word it recognises gets furigana —
            hidden until you tap it, so you can check yourself before you look.
          </Text>
          <Button label="Open the reader" variant="secondary" onPress={() => navigate('reader')} />
        </View>
      </Card>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>Build your own deck</Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            Struggling with a handful of kanji? Pick exactly the ones you want — whole kanji,
            individual words, or a mix — and practise only those.
          </Text>
          {isAuthenticated ? (
            <Button label="Open the deck builder" onPress={() => navigate('decks')} />
          ) : (
            <Banner>Sign in to build and save your own decks.</Banner>
          )}
        </View>
      </Card>

      <Card>
        <View style={styles.modeBody}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>Bamboo and the garden</Text>
          <Text style={[styles.modeDescription, { color: palette.textMuted }]}>
            Every point you score pays 10 bamboo. A reading that is only one character off still
            earns half a point — and half the bamboo. Spend it on plants, water features and
            decorations for your 8×8 garden.
          </Text>
          {isAuthenticated ? (
            <Button label="Open your garden" onPress={() => navigate('garden')} />
          ) : (
            <Banner>Sign in to start a garden — guests can practise, but earn no bamboo.</Banner>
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
