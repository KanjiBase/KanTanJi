import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { fetchDeck, listDecks } from '../api/decks';
import Banner from './Banner';
import Button from './Button';
import Card from './Card';
import Dialog from './Dialog';
import LessonPicker from './LessonPicker';
import TagPicker from './TagPicker';
import Checkbox from './Checkbox';
import OptionRow from './OptionRow';
import TextField from './TextField';
import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import type { ExerciseOptions } from '../exercises/base';
import { canPractise, DEFAULT_MODE, exercisePool, EXERCISES, getExercise, optionsFor } from '../exercises/registry';
import { usePreference } from '../hooks/usePreference';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n, type TranslationKey } from '../i18n';
import { spanOf } from '../lib/characters';
import { classDecks, classStudies, coverage as coveredBy, pickedCharacters, pickedLessons, startingDeck, studyOf } from '../lib/focus';
import { coverageIn, languageName, titleOf } from '../lib/languages';
import { withDeckChoice, type DeckChoice, type PracticeChoice } from '../lib/preferences';
import { countTags } from '../lib/tags';
import { deckVocab } from '../offline/generators';
import { cachedDeckList, downloadedDeckIds, getOfflineDeck } from '../offline/cache';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { Classroom, DeckDetail, DeckMeta, Lesson } from '../types';

/** Those the learner can start. */
const OFFERED = EXERCISES.filter((exercise) => exercise.offline);

/** Where a deck comes from, as the deck list filters it. */
type Source = 'all' | 'yours' | 'shared' | 'kanjibase';

const SOURCES: { value: Source; labelKey: TranslationKey }[] = [
  { value: 'all', labelKey: 'practice.sourceAll' },
  { value: 'yours', labelKey: 'practice.sourceYours' },
  { value: 'shared', labelKey: 'practice.sourceShared' },
  { value: 'kanjibase', labelKey: 'practice.sourceKanjiBase' },
];

/**
 * Whether a course's practice offers *Only words I can read* (words whose
 * every kanji the chosen lessons have already taught). Hidden for now, so
 * practice always takes every word; `true` brings the choice back. A
 * teacher's homework still offers it.
 */
const SHOW_READABLE_CHOICE = false;

function sourceOf(deck: DeckMeta): Exclude<Source, 'all'> {
  if (deck.kind === 'library') return 'kanjibase';
  return deck.is_owner ? 'yours' : 'shared';
}

type Props = { visible: boolean; onClose: () => void };

/**
 * Practice put together by hand: pick an exercise, pick a deck, press start.
 * The exercise comes first because there are only a few of them, while the deck
 * list can be long enough to need its search box and filter.
 *
 * It follows the class being studied for: then the decks are that class's, and
 * it opens on the lessons of the unit the class is at. What was picked last — the
 * exercise, the deck, the filter, each deck's lessons and tags, the exercises'
 * switches — is remembered for each class and for all study, on every device
 * of the account, and chosen again next time.
 */
export default function CustomPracticeDialog({ visible, onClose }: Props) {
  const { t } = useI18n();
  return (
    <Dialog
      wide
      visible={visible}
      title={t('practice.custom')}
      subtitle={t('practice.customHint')}
      onClose={onClose}
      headerAction={<Button size="sm" variant="ghost" label={t('common.close')} onPress={onClose} />}
    >
      <Choices />
    </Dialog>
  );
}

function Choices() {
  const { palette } = useTheme();
  const { focused } = useFocus();
  const scope = focused?.id ?? 'all';
  const [saved, save] = usePreference(focused === undefined ? null : (`practice:${scope}` as const));
  if (focused === undefined || saved === undefined) return <ActivityIndicator color={palette.primary} />;
  return <Practice key={scope} room={focused} saved={saved ?? {}} onChoice={save} />;
}

type PracticeProps = {
  /** The class being studied for; null is all study. */
  room: Classroom | null;
  /** The last choice, as it was when the page opened. */
  saved: PracticeChoice;
  onChoice: (choice: PracticeChoice) => void;
};

function Practice({ room, saved, onChoice }: PracticeProps) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { isAuthenticated, isGuest, user, isRestoring } = useAuth();
  const userId = user?.id ?? null;
  const { rules: gardenRules } = useGarden();
  //-- How practice pays, from the server's rules: shown to those it pays.
  const comboHint = (() => {
    const tiers = [...(gardenRules.combo_tiers ?? [])].sort((a, b) => a.at - b.at);
    if (tiers.length === 0 && !gardenRules.miss_penalty) return null;
    return t('decks.comboHint', {
      tiers: tiers
        .map((tier) =>
          t('decks.comboTier', { multiplier: String(Math.round(tier.multiplier * 10) / 10), count: tier.at }),
        )
        .join(', '),
      penalty: gardenRules.miss_penalty,
      max: Math.max(gardenRules.miss_penalty, gardenRules.miss_penalty_max),
    });
  })();
  const { isOnline } = useNetwork();
  const { version } = useSync();

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  //-- Whether the server has answered (or could not be reached): until then
  //-- the list is the device's copy, which may not have the newest decks yet.
  const [listAnswered, setListAnswered] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<string | null>(null);
  const [mode, setMode] = useState<string>(
    OFFERED.find((item) => item.key === saved.mode)?.key ?? DEFAULT_MODE,
  );
  const [query, setQuery] = useState('');
  const [source, setSource] = useState<Source>(
    SOURCES.find((item) => item.value === saved.source)?.value ?? 'all',
  );

  //-- A course deck's lessons, and which of them to practise. Empty = all.
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [chosenLessons, setChosenLessons] = useState<string[]>([]);
  //-- The kanji the class is at, where it is planned by kanji; choosing lessons ends it.
  const [classCharacters, setClassCharacters] = useState<string[]>([]);
  //-- The chosen deck in full: its word tags are counted over the words the
  //-- chosen lessons and level put in play. Which tags to practise; empty = any.
  const [deckDetail, setDeckDetail] = useState<DeckDetail | null>(null);
  const [chosenTags, setChosenTags] = useState<string[]>([]);
  //-- `readable`: only words whose every kanji is already taught at that point.
  const [words, setWords] = useState<'all' | 'readable'>('all');
  //-- The exercises' switches; each exercise takes only its own.
  const [options, setOptions] = useState<ExerciseOptions>(saved.options ?? {});

  //-- The choice as it stands. Changed only by the learner's own picks, never
  //-- by what the page chose for them, or a class's lessons would be taken for
  //-- the learner's.
  const remembered = useRef<PracticeChoice>(saved);
  const keep = (choice: PracticeChoice) => {
    remembered.current = choice;
    onChoice(choice);
  };
  const remember = (patch: Partial<PracticeChoice>) => keep({ ...remembered.current, ...patch });
  const rememberDeck = (deckId: string | null, patch: Omit<DeckChoice, 'at'>) => {
    if (deckId) keep(withDeckChoice(remembered.current, deckId, patch, Date.now()));
  };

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
  // Both wait for the saved session: before it is restored the device's copy
  // and the server's answer would be a signed-out visitor's, without the
  // learner's own decks.
  useEffect(() => {
    if (isRestoring) return;
    void cachedDeckList().then((list) => {
      if (!list) return;
      setDecks((current) => current ?? list);
    });
  }, [isRestoring, userId]);

  // …then the server's, which also writes it through for next time.
  useEffect(() => {
    if (isRestoring) return;
    const controller = new AbortController();
    listDecks(controller.signal)
      .then((list) => {
        setDecks(list);
        setListAnswered(true);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        setListAnswered(true);
        setError(err instanceof ApiError ? err.message : t('practice.loadFailed'));
      });
    return () => controller.abort();
  }, [t, version, isRestoring, userId]);

  const offered = useMemo(() => (decks && room ? classDecks(decks, room) : decks), [decks, room]);

  // Offline, only decks saved to the device can be practised, so the pre-selected
  // deck may not be a usable one.
  const usable = (deckId: string) => isOnline || savedIds.has(deckId);
  // Pre-select a deck so a one-tap start is possible: the one picked last, if
  // it is still there, else the first (a class's first is the one it studies).
  // Offline it has to be one on the device. A deck the device's copy of the
  // list does not have yet may be newer than it: the server's answer is waited
  // for before falling back to another. One no longer offered gives way too.
  useEffect(() => {
    if (!offered) return;
    if (selected !== null && usable(selected) && offered.some((deck) => deck.id === selected)) return;
    const wanted = remembered.current.deck_id ?? (room && classStudies(room).find((study) => study.available)?.deck_id);
    if (wanted && !listAnswered && !offered.some((deck) => deck.id === wanted)) return;
    setSelected(startingDeck(offered.filter((deck) => usable(deck.id)), remembered.current)?.id ?? null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offered, room, selected, isOnline, savedIds, listAnswered]);

  const selectedDeck = offered?.find((deck) => deck.id === selected) ?? null;
  // Only a course knows which words use kanji its lessons have not taught yet.
  const isCourse = selectedDeck?.kind === 'library';

  // Tags of the words the chosen lessons and level put in play — the words
  // practice would draw from, before the tags narrow them.
  const maxLevel = words === 'readable' && isCourse ? 0 : null;
  const hasTags = useMemo(
    () => Boolean(deckDetail?.entries.some((entry) => entry.vocab.some((item) => (item.labels ?? []).length > 0))),
    [deckDetail],
  );
  const tags = useMemo(
    () =>
      deckDetail
        ? countTags(
            deckVocab(deckDetail, {
              lessonKeys: chosenLessons, characters: classCharacters, maxLevel, language: meaningLanguage,
            }),
          )
        : [],
    [deckDetail, chosenLessons, classCharacters, maxLevel, meaningLanguage],
  );

  // The words the exercise can ask with everything chosen above. A course word
  // without a meaning in the chosen language is not among them, so a course
  // hardly translated yet may have none: that is said before starting.
  // A deck built from courses has no coverage of its own, so what the primary
  // language would ask is compared too.
  const [wordsToAsk, wordsInPrimary] = useMemo(() => {
    if (!deckDetail) return [null, 0];
    const pool = { lessonKeys: chosenLessons, characters: classCharacters, maxLevel, labels: chosenTags };
    return [
      exercisePool(deckDetail, mode, { ...pool, language: meaningLanguage }).length,
      exercisePool(deckDetail, mode, pool).length,
    ];
  }, [deckDetail, mode, chosenLessons, classCharacters, maxLevel, chosenTags, meaningLanguage]);
  const coverage = selectedDeck ? coverageIn(selectedDeck, meaningLanguage) : null;
  const untranslated =
    wordsToAsk !== null && (wordsToAsk < wordsInPrimary || (coverage !== null && coverage < 100));
  const nothingToAsk = untranslated && !canPractise(mode, wordsToAsk);

  // A deck's lessons (a course's, or a personal deck's own) and its word tags
  // come with the deck itself. The device's copy shows at once (and is all
  // there is offline); then the server's, which `fetchDeck` revalidates by
  // ETag. A copy from before the deck was edited — lessons or tags added in
  // the deck editor, a KanjiBase release — would otherwise hide them until
  // the next full sync.
  useEffect(() => {
    setLessons([]);
    setDeckDetail(null);
    if (!selected) return;
    let cancelled = false;
    (async () => {
      try {
        const local = await getOfflineDeck(selected);
        if (cancelled) return;
        if (local) {
          setLessons(local.lessons ?? []);
          setDeckDetail(local);
        }
        const deck = await fetchDeck(selected);
        if (cancelled || deck === local) return;
        setLessons(deck.lessons ?? []);
        setDeckDetail(deck);
      } catch {
        // No lessons or tags to offer; the whole deck can still be practised.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selected]);

  // The lessons to start from (`pickedLessons`) and the tags last picked in
  // this deck, kept to those the copy at hand has: the device's first, then the
  // server's, which may have some the device's does not yet. Chosen again when
  // the class turns out to cover other lessons than the device's copy says.
  const study = studyOf(room, selected);
  const covered = JSON.stringify(coveredBy(study));
  const [lessonsGone, setLessonsGone] = useState(false);
  useEffect(() => {
    const last = selected ? remembered.current.decks?.[selected] : undefined;
    setClassCharacters(pickedCharacters(study, last, deckDetail?.id === selected ? deckDetail?.lessons ?? [] : []));
    if (!deckDetail || deckDetail.id !== selected) {
      const all = new Set([...(study?.lesson_keys ?? []), ...(last?.lessons ?? [])]);
      setChosenLessons(pickedLessons(study, last, all).lessons);
      setChosenTags(last?.tags ?? []);
      setLessonsGone(false);
      return;
    }
    const keys = new Set((deckDetail.lessons ?? []).map((lesson) => lesson.key));
    const labels = new Set(deckDetail.entries.flatMap((entry) => entry.vocab.flatMap((item) => item.labels ?? [])));
    const picked = pickedLessons(study, last, keys);
    setChosenLessons(picked.lessons);
    setLessonsGone(picked.gone && picked.lessons.length === 0);
    setChosenTags((last?.tags ?? []).filter((tag) => labels.has(tag)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, deckDetail, covered]);

  const selectedMode = getExercise(mode)!;
  const start = () => {
    if (selected === null) return;
    // Guests may practise; only saving progress needs an account.
    if (!isAuthenticated && !isGuest) {
      navigate('login', { redirectTo: 'decks' });
      return;
    }
    const chosen = {
      deckId: selected,
      mode,
      lessonKeys: chosenLessons.length > 0 ? chosenLessons : undefined,
      maxLevel: words === 'readable' && isCourse ? 0 : undefined,
      labels: chosenTags.length > 0 ? chosenTags : undefined,
      words: classCharacters.length > 0 ? { characters: classCharacters } : undefined,
    };
    if (selectedMode.selfGraded) navigate('review', { set: 'custom', ...chosen });
    else navigate('quiz', { ...chosen, options: optionsFor(selectedMode, options) });
  };

  //-- How many decks each source has, for the filter's labels.
  const counts = useMemo(() => {
    const result: Record<Source, number> = { all: 0, yours: 0, shared: 0, kanjibase: 0 };
    for (const deck of offered ?? []) {
      result.all += 1;
      result[sourceOf(deck)] += 1;
    }
    return result;
  }, [offered]);
  const sourceChoices = SOURCES.filter((item) => item.value === 'all' || counts[item.value] > 0);
  // A source with no chip (no decks, or nothing to choose between) filters nothing.
  const inSource =
    sourceChoices.length > 2 && sourceChoices.some((item) => item.value === source) ? source : 'all';
  const needle = query.trim().toLocaleLowerCase();
  // Filtering only hides decks: the selection stays, and the summary at the
  // bottom still names it.
  const shownDecks = (offered ?? []).filter(
    (deck) =>
      (inSource === 'all' || sourceOf(deck) === inSource) &&
      (!needle || titleOf(deck, meaningLanguage).toLocaleLowerCase().includes(needle)),
  );

  return (
    <>
      {error ? <Banner tone="error">{error}</Banner> : null}
      {!isOnline ? <Banner>{t('practice.offlineOnlySaved')}</Banner> : null}

      {/* 1 — the exercise, one to a line: the hints are what tells them apart. */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>
          {t('practice.chooseMode')}
        </Text>
        <View style={styles.modeList}>
          {OFFERED.map((item) => {
            const active = item.key === mode;
            return (
              <Pressable
                key={item.key}
                accessibilityRole="radio"
                accessibilityState={{ selected: active }}
                onPress={() => {
                  setMode(item.key);
                  remember({ mode: item.key });
                }}
                style={({ hovered }: any) => [
                  styles.modeRow,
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
                <Checkbox state={active ? 'checked' : 'unchecked'} size={20} />
                <View style={styles.modeText}>
                  <Text style={[styles.modeTitle, { color: palette.text }]}>{t(item.labelKey)}</Text>
                  <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
                    {t(item.hintKey)}
                  </Text>
                </View>
              </Pressable>
            );
          })}
        </View>
        {selectedMode.options.map((option) => (
          <View key={option.key} style={styles.writeChoice}>
            <OptionRow<'off' | 'on'>
              selected={options[option.key] ? 'on' : 'off'}
              onSelect={(value) => {
                const next = { ...options, [option.key]: value === 'on' };
                setOptions(next);
                remember({ options: next });
              }}
              choices={[
                { value: 'off', label: t(option.offKey) },
                { value: 'on', label: t(option.onKey) },
              ]}
            />
            <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
              {t(options[option.key] ? option.onHintKey : option.offHintKey)}
            </Text>
          </View>
        ))}
      </View>

      {/* 2 — the deck */}
      <View style={styles.section}>
        <View style={styles.sectionHead}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('practice.chooseDeck')}
          </Text>
          {/* Building a deck is its own page, reached from here — the same
              shape as creating a class. */}
          {isAuthenticated && isOnline ? (
            <Button
              size="sm"
              label={t('decks.newDeck')}
              variant="secondary"
              onPress={() => navigate('builder')}
            />
          ) : null}
        </View>

        {offered && offered.length > 0 ? (
          <View style={styles.toolbar}>
            <View style={styles.search}>
              <TextField
                value={query}
                onChangeText={setQuery}
                placeholder={t('practice.searchDecks')}
                accessibilityLabel={t('practice.searchDecks')}
                autoCorrect={false}
                style={styles.searchInput}
              />
            </View>
            {/* Only the sources that have decks; with just one, nothing to filter. */}
            {sourceChoices.length > 2 ? (
              <OptionRow<Source>
                size="sm"
                selected={inSource}
                onSelect={(value) => {
                  setSource(value);
                  remember({ source: value });
                }}
                choices={sourceChoices.map((item) => ({
                  value: item.value,
                  label: `${t(item.labelKey)} · ${counts[item.value]}`,
                }))}
              />
            ) : null}
          </View>
        ) : null}

        {offered === null && error === null ? (
          <ActivityIndicator color={palette.primary} />
        ) : decks?.length === 0 ? (
          <Banner>{t('home.noDecks')}</Banner>
        ) : room && offered?.length === 0 ? (
          <Banner>{t('practice.classHasNoDecks')}</Banner>
        ) : shownDecks.length === 0 ? (
          <Banner>{t('practice.noDeckMatches')}</Banner>
        ) : (
          <View style={[styles.list, isWide && styles.rowWrap]}>
            {shownDecks.map((deck) => {
              const active = deck.id === selected;
              const available = usable(deck.id);
              const translated = coverageIn(deck, meaningLanguage);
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
                    onPress={() => {
                      setSelected(deck.id);
                      remember({ deck_id: deck.id });
                    }}
                    style={styles.deckSelect}
                  >
                    <View style={styles.deckHead}>
                      <Checkbox state={active ? 'checked' : 'unchecked'} size={20} />
                      <Text style={[styles.deckTitle, { color: palette.text }]} numberOfLines={2}>
                        {titleOf(deck, meaningLanguage)}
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
                      {translated !== null && translated < 100 ? (
                        <Tag
                          label={t('practice.coverage', {
                            language: languageName(meaningLanguage, t),
                            percent: translated,
                          })}
                          tone="warning"
                        />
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

                  {/* Editing writes to the server as you go, so it is the one
                      per-deck action that needs a connection. `can_edit` comes
                      from the server: it is a custom selection *and* it is
                      yours. A deck a teacher shared with your class is neither. */}
                  {/* A deck you built opens in the builder; a deck you
                      imported, in the deck editor. */}
                  {isOnline && deck.can_edit ? (
                    <Button
                      size="sm"
                      label={t('common.edit')}
                      variant="ghost"
                      onPress={() => navigate('builder', { editDeckId: deck.id })}
                    />
                  ) : isOnline && deck.is_owner && deck.kind === 'personal' ? (
                    <Button
                      size="sm"
                      label={t('common.edit')}
                      variant="ghost"
                      onPress={() => navigate('deckEditor', { deckId: deck.id })}
                    />
                  ) : null}
                </View>
              );
            })}
          </View>
        )}
      </View>

      {/* 2b — a course deck's lessons, and how strict to be about kanji not
          taught yet. Only shown for decks that have lessons. */}
      {lessons.length > 0 ? (
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('practice.chooseLessons')}
          </Text>
          {/* Names only: a lesson can hold a hundred kanji, which come up
              in a tooltip on hover (or a long press). */}
          {lessonsGone ? <Banner>{t('practice.classLessonsGone')}</Banner> : null}
          {classCharacters.length > 0 ? (
            <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
              {t('practice.classCharacters', {
                kanji: spanOf(classCharacters, lessons.flatMap((lesson) => lesson.kanji)),
              })}
            </Text>
          ) : null}
          <LessonPicker
            lessons={lessons}
            selected={chosenLessons}
            other={classCharacters.length > 0}
            onChange={(next) => {
              setChosenLessons(next);
              setClassCharacters([]);
              setLessonsGone(false);
              rememberDeck(selected, { lessons: next, class_lessons: coveredBy(study) });
            }}
          />
          {isCourse && SHOW_READABLE_CHOICE ? (
            <>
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
            </>
          ) : null}
        </View>
      ) : null}

      {/* 2c — the deck's word tags, for any deck that has some. */}
      {hasTags ? (
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('tags.chooseTags')}</Text>
          <TagPicker
            tags={tags}
            selected={chosenTags}
            onChange={(next) => {
              setChosenTags(next);
              rememberDeck(selected, { tags: next });
            }}
          />
          <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
            {chosenTags.length ? t('tags.someHint') : t('tags.anyHint')}
          </Text>
        </View>
      ) : null}

      {/* 3 — go */}
      <Card>
        <View style={styles.startBlock}>
          <Text style={[styles.startSummary, { color: palette.textMuted }]}>
            {selectedDeck
              ? t('practice.startOn', {
                  deck: titleOf(selectedDeck, meaningLanguage),
                  mode: [
                    t(selectedMode.labelKey),
                    ...selectedMode.options.filter((option) => options[option.key]).map((option) => t(option.onKey)),
                  ].join(' · '),
                })
              : t('practice.pickFirst')}
          </Text>
          {nothingToAsk ? (
            <>
              <Banner tone="info">
                {t('practice.noneInLanguage', { language: languageName(meaningLanguage, t) })}
              </Banner>
              <Button
                size="sm"
                variant="secondary"
                label={t('practice.openSettings')}
                onPress={() => navigate('settings')}
              />
            </>
          ) : untranslated ? (
            <Text style={[styles.deckMeta, { color: palette.textMuted }]}>
              {t('practice.wordsInLanguage', {
                count: wordsToAsk,
                language: languageName(meaningLanguage, t),
              })}
            </Text>
          ) : null}
          {isAuthenticated && comboHint && !selectedMode.selfGraded ? (
            <Text style={[styles.deckMeta, { color: palette.textMuted }]}>{comboHint}</Text>
          ) : null}
          <Button
            label={t('practice.start')}
            disabled={selected === null || nothingToAsk}
            onPress={start}
            fullWidth={!isWide}
          />
        </View>
      </Card>
    </>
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
  section: { gap: spacing.md },
  writeChoice: { gap: spacing.xs },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  sectionHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  toolbar: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  search: { flexGrow: 1, flexBasis: 240 },
  searchInput: { paddingVertical: spacing.sm },
  list: { gap: spacing.md },
  modeList: { gap: spacing.sm },
  modeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  modeText: { flex: 1, gap: 2 },
  modeTitle: { fontSize: 16, fontWeight: '700' },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap' },
  deckCard: {
    borderWidth: 1.5,
    borderRadius: radius.lg,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    gap: spacing.xs,
    flexDirection: 'row',
    alignItems: 'center',
  },
  deckCardHalf: { flexGrow: 1, flexBasis: 300 },
  deckSelect: { gap: spacing.xs, flex: 1, minWidth: 0 },
  deckHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  deckTitle: { fontSize: 16, fontWeight: '700', flexShrink: 1 },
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
  startBlock: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.lg,
  },
  startSummary: { fontSize: 15, flexShrink: 1 },
});
