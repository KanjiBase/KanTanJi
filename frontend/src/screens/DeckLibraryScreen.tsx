import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { fetchDeck, listDecks } from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n, type TranslationKey } from '../i18n';
import { cachedDeckList, downloadedDeckIds, getOfflineDeck } from '../offline/cache';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { DeckMeta, Lesson } from '../types';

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
  { key: 'imi_to_tango', labelKey: 'practice.modeWord', hintKey: 'practice.modeWordHint' },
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
  const { version } = useSync();

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<string | null>(null);
  const [mode, setMode] = useState<string>(MODES[0].key);

  //-- A course deck's lessons, and which of them to practise. Empty = all.
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [chosenLessons, setChosenLessons] = useState<string[]>([]);
  //-- `readable`: only words whose every kanji is already taught at that point.
  const [words, setWords] = useState<'all' | 'readable'>('all');

  //-- Which decks have a copy on this device. Every sync downloads every deck
  //-- in the list, so this is "all of them" once the first sync has run.
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());

  const refreshSaved = useCallback(async () => {
    setSavedIds(await downloadedDeckIds());
  }, []);

  useEffect(() => {
    void refreshSaved();
  }, [refreshSaved, version]);

  // The list on the device first, so the page renders at once, offline or not…
  useEffect(() => {
    void cachedDeckList().then((list) => {
      if (!list) return;
      setDecks((current) => current ?? list);
      setSelected((current) => current ?? list[0]?.id ?? null);
    });
  }, []);

  // …then the server's, which also writes it through for next time.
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
  }, [t, version]);

  // Offline, only decks saved to the device can be practised, so the pre-selected
  // deck may not be a usable one.
  const usable = (deckId: string) => isOnline || savedIds.has(deckId);
  useEffect(() => {
    if (selected !== null && !usable(selected)) {
      setSelected(decks?.find((deck) => savedIds.has(deck.id))?.id ?? null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOnline, savedIds, decks, selected]);

  const selectedDeck = decks?.find((deck) => deck.id === selected) ?? null;

  // A course deck's lessons come with the deck itself — from the device's
  // copy when there is one, so this works offline too.
  useEffect(() => {
    setChosenLessons([]);
    setLessons([]);
    if (!selected || !selectedDeck?.lesson_count) return;
    let cancelled = false;
    (async () => {
      try {
        const deck = (await getOfflineDeck(selected)) ?? (await fetchDeck(selected));
        if (!cancelled) setLessons(deck.lessons ?? []);
      } catch {
        // No lessons to offer; the whole deck can still be practised.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selected, selectedDeck?.lesson_count]);

  const toggleLesson = (key: string) =>
    setChosenLessons((current) =>
      current.includes(key) ? current.filter((value) => value !== key) : [...current, key],
    );

  const start = () => {
    if (selected === null) return;
    // Guests may practise; only saving progress needs an account.
    if (!isAuthenticated && !isGuest) {
      navigate('login', { redirectTo: 'decks' });
      return;
    }
    navigate('quiz', {
      deckId: selected,
      mode,
      lessonKeys: chosenLessons.length > 0 ? chosenLessons : undefined,
      maxLevel: words === 'readable' ? 0 : undefined,
    });
  };

  const selectedMode = MODES.find((item) => item.key === mode) ?? MODES[0];

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('practice.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('practice.subtitle')}</Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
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
                      {deck.lesson_count ? (
                        <Tag label={t('decks.lessonCount', { count: deck.lesson_count })} tone="muted" />
                      ) : null}
                      {deck.is_custom && !deck.is_owner ? (
                        <Tag label={t('decks.sharedTag')} tone="muted" />
                      ) : null}
                      {/* Being on the device is the normal case and goes
                          unsaid; only a deck the device does not have yet —
                          not synced, so not practisable offline — is flagged. */}
                      {savedIds.has(deck.id) ? null : (
                        <Tag label={t('practice.notAvailableOffline')} tone="warning" />
                      )}
                    </View>
                  </Pressable>

                  {/* Per-deck upkeep. Starting practice is the one button at the
                      bottom of the page, so these stay quiet secondary actions. */}
                  {/* Editing writes to the server as you go, so it is the one
                      per-deck action that needs a connection. Downloading needs
                      no button any more: every sync does it. */}
                  {isOnline && deck.can_edit ? (
                    <View style={styles.deckActions}>
                      {/* `can_edit` comes from the server: it is a custom
                          selection *and* it is yours. A deck a teacher shared
                          with your class is neither. */}
                      <Button
                        label={t('common.edit')}
                        variant="ghost"
                        onPress={() => navigate('builder', { editDeckId: deck.id })}
                      />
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

      {/* 2b — a course deck's lessons, and how strict to be about kanji not
          taught yet. Only shown for decks that have lessons. */}
      {lessons.length > 0 ? (
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('practice.chooseLessons')}
          </Text>
          <View style={styles.chips}>
            <Pressable
              accessibilityRole="checkbox"
              accessibilityState={{ checked: chosenLessons.length === 0 }}
              onPress={() => setChosenLessons([])}
              style={[
                styles.chip,
                {
                  backgroundColor: chosenLessons.length === 0 ? palette.primarySoft : palette.surface,
                  borderColor: chosenLessons.length === 0 ? palette.primary : palette.border,
                },
              ]}
            >
              <Text style={[styles.chipText, { color: palette.text }]}>{t('practice.allLessons')}</Text>
            </Pressable>
            {lessons.map((lesson) => {
              const active = chosenLessons.includes(lesson.key);
              return (
                <Pressable
                  key={lesson.key}
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: active }}
                  onPress={() => toggleLesson(lesson.key)}
                  style={[
                    styles.chip,
                    {
                      backgroundColor: active ? palette.primarySoft : palette.surface,
                      borderColor: active ? palette.primary : palette.border,
                    },
                  ]}
                >
                  <Text style={[styles.chipText, { color: palette.text }]}>{lesson.name}</Text>
                  <Text style={[styles.chipMeta, { color: palette.textMuted }]}>
                    {lesson.kanji.join('')}
                  </Text>
                </Pressable>
              );
            })}
          </View>
          <OptionRow<'all' | 'readable'>
            selected={words}
            onSelect={setWords}
            choices={[
              { value: 'all', label: t('practice.wordsAll') },
              { value: 'readable', label: t('practice.wordsReadable') },
            ]}
          />
          <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
            {words === 'readable' ? t('practice.wordsReadableHint') : t('practice.wordsAllHint')}
          </Text>
        </View>
      ) : null}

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

function Tag({ label, tone }: { label: string; tone: 'primary' | 'success' | 'muted' | 'warning' }) {
  const { palette } = useTheme();
  const backgrounds = {
    primary: palette.primarySoft,
    success: palette.successSoft,
    muted: palette.surfaceAlt,
    warning: palette.warningSoft,
  } as const;
  const colors = {
    primary: palette.primary,
    success: palette.success,
    muted: palette.textMuted,
    warning: palette.warning,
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
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },
  chipText: { fontSize: 14, fontWeight: '600' },
  chipMeta: { fontSize: 13 },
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
