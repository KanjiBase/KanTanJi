import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n, type TranslationKey } from '../i18n';
import { listSavedDecks, saveDeckOffline } from '../offline/cache';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { DeckMeta } from '../types';

/**
 * The two exercises, as the learner picks between them.
 *
 * Held locally rather than read from `GET /quiz/modes` for two reasons: the
 * labels are translated here, and the picker has to work offline. The keys are
 * the generator keys the backend registers — adding a generator means adding a
 * line here too.
 */
const MODES: { key: string; labelKey: TranslationKey; hintKey: TranslationKey }[] = [
  { key: 'tango_to_imi', labelKey: 'practice.modeChoice', hintKey: 'practice.modeChoiceHint' },
  { key: 'tango_to_reading', labelKey: 'practice.modeWriting', hintKey: 'practice.modeWritingHint' },
];

/**
 * Every deck the learner can practise, and the one place practice starts from.
 *
 * Pick a deck, pick an exercise, press start — which is why the top bar carries
 * no "Practice" link: you cannot get here without having chosen what to study.
 */
export default function DeckLibraryScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { isAuthenticated, isGuest } = useAuth();
  const { isOnline } = useNetwork();

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selected, setSelected] = useState<string | null>(null);
  const [mode, setMode] = useState<string>(MODES[0].key);

  //-- Which decks are available offline, and which one is downloading.
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState<string | null>(null);

  const refreshSaved = useCallback(async () => {
    setSavedIds(new Set((await listSavedDecks()).map((deck) => deck.id)));
  }, []);

  useEffect(() => {
    void refreshSaved();
  }, [refreshSaved]);

  useEffect(() => {
    const controller = new AbortController();
    listDecks(controller.signal)
      .then((list) => {
        setDecks(list);
        // Pre-select the first deck so a one-tap start is possible; offline that
        // has to be a deck actually on the device.
        setSelected((current) => current ?? list[0]?.id ?? null);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('practice.loadFailed'));
      });
    return () => controller.abort();
  }, [t]);

  // Offline, only decks saved to the device can be practised, so the pre-selected
  // deck may not be a usable one.
  const usable = (deckId: string) => isOnline || savedIds.has(deckId);
  useEffect(() => {
    if (selected !== null && !usable(selected)) {
      setSelected(decks?.find((deck) => savedIds.has(deck.id))?.id ?? null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOnline, savedIds, decks, selected]);

  const saveForOffline = async (deckId: string, title: string) => {
    setSaving(deckId);
    setError(null);
    setNotice(null);
    try {
      await saveDeckOffline(deckId);
      await refreshSaved();
      setNotice(t('offline.deckSaved', { title }));
    } catch {
      setError(t('offline.saveFailed'));
    } finally {
      setSaving(null);
    }
  };

  const start = () => {
    if (selected === null) return;
    // Guests may practise; only saving progress needs an account.
    if (!isAuthenticated && !isGuest) {
      navigate('login', { redirectTo: 'decks' });
      return;
    }
    navigate('quiz', { deckId: selected, mode });
  };

  const selectedDeck = decks?.find((deck) => deck.id === selected) ?? null;
  const selectedMode = MODES.find((item) => item.key === mode) ?? MODES[0];

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('practice.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('practice.subtitle')}</Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {!isOnline ? <Banner>{t('practice.offlineOnlySaved')}</Banner> : null}

      {/* 1 — the deck */}
      <View style={styles.section}>
        <View style={styles.sectionHead}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('practice.chooseDeck')}
          </Text>
          {/* Building a deck is its own page, reached from here — the same
              shape as creating a class. */}
          {isAuthenticated && isOnline ? (
            <Button
              label={t('decks.newDeck')}
              variant="secondary"
              onPress={() => navigate('builder')}
            />
          ) : null}
        </View>

        {decks === null && error === null ? (
          <ActivityIndicator color={palette.primary} />
        ) : decks?.length === 0 ? (
          <Banner>{t('home.noDecks')}</Banner>
        ) : (
          <View style={[styles.list, isWide && styles.rowWrap]}>
            {decks?.map((deck) => {
              const active = deck.id === selected;
              const available = usable(deck.id);
              return (
                // A plain View, with the radio inside it: the per-deck buttons
                // must not be nested inside a radio, on the page or in the
                // accessibility tree.
                <View
                  key={deck.id}
                  style={[
                    styles.deckCard,
                    isWide && styles.deckCardHalf,
                    {
                      backgroundColor: active ? palette.primarySoft : palette.surface,
                      borderColor: active ? palette.primary : palette.border,
                      opacity: available ? 1 : 0.5,
                    },
                  ]}
                >
                  <Pressable
                    accessibilityRole="radio"
                    accessibilityState={{ selected: active, disabled: !available }}
                    disabled={!available}
                    onPress={() => setSelected(deck.id)}
                    style={styles.deckSelect}
                  >
                    <View style={styles.deckHead}>
                      <Checkbox state={active ? 'checked' : 'unchecked'} size={20} />
                      <Text style={[styles.deckTitle, { color: palette.text }]} numberOfLines={2}>
                        {deck.title}
                      </Text>
                    </View>

                    <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
                      {t('decks.wordsFrom', { words: deck.vocab_count, kanji: deck.kanji_count })}
                    </Text>

                    <View style={styles.tags}>
                      {deck.is_owner ? <Tag label={t('home.yours')} tone="primary" /> : null}
                      {deck.is_custom && !deck.is_owner ? (
                        <Tag label={t('decks.sharedTag')} tone="muted" />
                      ) : null}
                      {savedIds.has(deck.id) ? (
                        <Tag label={t('offline.savedDeck')} tone="success" />
                      ) : !isOnline ? (
                        <Tag label={t('practice.notAvailableOffline')} tone="muted" />
                      ) : null}
                    </View>
                  </Pressable>

                  {/* Per-deck upkeep. Starting practice is the one button at the
                      bottom of the page, so these stay quiet secondary actions. */}
                  {isOnline ? (
                    <View style={styles.deckActions}>
                      {/* `can_edit` comes from the server: it is a custom
                          selection *and* it is yours. A deck a teacher shared
                          with your class is neither. */}
                      {deck.can_edit ? (
                        <Button
                          label={t('common.edit')}
                          variant="ghost"
                          onPress={() => navigate('builder', { editDeckId: deck.id })}
                        />
                      ) : null}
                      {savedIds.has(deck.id) ? null : (
                        <Button
                          label={saving === deck.id ? t('offline.saving') : t('offline.saveDeck')}
                          variant="ghost"
                          loading={saving === deck.id}
                          onPress={() => saveForOffline(deck.id, deck.title)}
                        />
                      )}
                    </View>
                  ) : null}
                </View>
              );
            })}
          </View>
        )}
      </View>

      {/* 2 — the exercise */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>
          {t('practice.chooseMode')}
        </Text>
        <View style={[styles.list, isWide && styles.rowWrap]}>
          {MODES.map((item) => {
            const active = item.key === mode;
            return (
              <Pressable
                key={item.key}
                accessibilityRole="radio"
                accessibilityState={{ selected: active }}
                onPress={() => setMode(item.key)}
                style={({ hovered }: any) => [
                  styles.modeCard,
                  isWide && styles.deckCardHalf,
                  {
                    backgroundColor: active ? palette.primarySoft : palette.surface,
                    borderColor: active
                      ? palette.primary
                      : hovered
                        ? palette.textMuted
                        : palette.border,
                  },
                ]}
              >
                <View style={styles.deckHead}>
                  <Checkbox state={active ? 'checked' : 'unchecked'} size={20} />
                  <Text style={[styles.deckTitle, { color: palette.text }]}>
                    {t(item.labelKey)}
                  </Text>
                </View>
                <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
                  {t(item.hintKey)}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {/* 3 — go */}
      <Card>
        <View style={styles.startBlock}>
          <Text style={[styles.startSummary, { color: palette.textMuted }]}>
            {selectedDeck
              ? t('practice.startOn', {
                  deck: selectedDeck.title,
                  mode: t(selectedMode.labelKey),
                })
              : t('practice.pickFirst')}
          </Text>
          <Button
            label={t('practice.start')}
            disabled={selected === null}
            onPress={start}
            fullWidth={!isWide}
          />
        </View>
      </Card>
    </Screen>
  );
}

function Tag({ label, tone }: { label: string; tone: 'primary' | 'success' | 'muted' }) {
  const { palette } = useTheme();
  const backgrounds = {
    primary: palette.primarySoft,
    success: palette.successSoft,
    muted: palette.surfaceAlt,
  } as const;
  const colors = {
    primary: palette.primary,
    success: palette.success,
    muted: palette.textMuted,
  } as const;

  return (
    <View style={[styles.tag, { backgroundColor: backgrounds[tone] }]}>
      <Text style={[styles.tagText, { color: colors[tone] }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  section: { gap: spacing.lg },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  sectionHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  list: { gap: spacing.md },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap' },
  deckCard: {
    borderWidth: 1.5,
    borderRadius: radius.lg,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  deckCardHalf: { flexGrow: 1, flexBasis: 300 },
  deckSelect: { gap: spacing.sm },
  modeCard: {
    borderWidth: 1.5,
    borderRadius: radius.lg,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  deckHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  deckTitle: { fontSize: 17, fontWeight: '700', flexShrink: 1 },
  deckMeta: { fontSize: 13, lineHeight: 19 },
  tags: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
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
    gap: spacing.xs,
  },
  startBlock: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.lg,
  },
  startSummary: { fontSize: 15, flexShrink: 1 },
});
