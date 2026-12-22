import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { createCustomDeck, fetchCustomDeck, fetchDeck, listDecks, updateCustomDeck } from '../api/decks';
import Banner from '../components/Banner';
import BuilderBar from '../components/BuilderBar';
import BuilderLessonsDialog from '../components/BuilderLessonsDialog';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import ConfirmDialog from '../components/ConfirmDialog';
import KanjiTile from '../components/KanjiTile';
import LessonMenu from '../components/LessonMenu';
import Screen from '../components/Screen';
import SearchSelect from '../components/SearchSelect';
import TextField from '../components/TextField';
import WordChecklist from '../components/WordChecklist';
import WordPickerDialog from '../components/WordPickerDialog';
import { useDeckSelection } from '../hooks/useDeckSelection';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { lessonNameOf, titleOf } from '../lib/languages';
import { groupEntries, groupWordCount, lessonGroups, NO_LESSON, type LessonGroup } from '../lib/builderLessons';
import {
  assign,
  fromSaved,
  lessonOf,
  lessonsPayload,
  lessonSizes,
  NO_LESSONS,
  sentWithSavedKeys,
  setLessons,
  withSavedKeys,
  type BuiltLessons,
  type LessonTarget,
} from '../lib/customLessons';
import { meaningOf } from '../lib/meaning';
import { tagName } from '../lib/tags';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import { isKanaEntry } from '../offline/kana';
import { radius, spacing, useTheme } from '../theme';
import type { CustomLesson, DeckDetail, DeckMeta, KanjiEntry, SourcePick, VocabItem } from '../types';

type Props = {
  /** Opens the builder on an existing custom deck for editing. */
  editDeckId?: string;
};

/** A source's lessons, as the page shows them (narrowed by the search). */
type SourceView = {
  deck: DeckDetail;
  /** Every lesson group, unfiltered: what a lesson's checkbox acts on. */
  groups: LessonGroup[];
  /** The groups with something matching the search, cut down to the matches. */
  shown: LessonGroup[];
};

const groupId = (deck: DeckDetail, group: LessonGroup) => `${deck.id}:${group.key}`;

/** The set with `key` added, or taken out if it was in. */
function toggled(set: Set<string>, key: string): Set<string> {
  const next = new Set(set);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  return next;
}

/**
 * A deck as it would be saved: its name, what it takes from each source, in
 * a fixed order, and its lessons. Equal signatures mean nothing to save.
 */
function signatureOf(picks: SourcePick[], title: string, lessons: CustomLesson[]): string {
  return JSON.stringify([
    title.trim(),
    picks
      .filter((pick) => pick.kanji.length > 0 || pick.vocab_ids.length > 0)
      .map((pick) => [pick.deck_id, [...pick.kanji].sort(), [...pick.vocab_ids].sort()])
      .sort((a, b) => String(a[0]).localeCompare(String(b[0]))),
    lessons,
  ]);
}

const UNTOUCHED = signatureOf([], '', []);

/**
 * Builds a custom deck from library courses and the learner's own decks.
 *
 * Each source is laid out lesson by lesson, every word in its own lesson: a
 * section whose words sit in several lessons (an imported textbook's words
 * without kanji) shows up in each, with just that lesson's words. A lesson
 * holds its words without kanji as a checklist, then its kanji as a grid of
 * tiles. On a desktop the lessons are a list on the left and the open one
 * fills the right; on a phone they fold open one under another. With several
 * sources each whole deck folds away too, on either. Folding never drops what
 * is picked. What is picked, and Save, sit in a bar pinned below the page.
 *
 * The deck may have lessons of its own, named in a dialog the bar opens. Each
 * kanji tile then has a menu for its lesson, and so do a lesson's words
 * without kanji and the lesson as a whole.
 */
export default function DeckBuilderScreen({ editDeckId }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isWide, breakpoint, width } = useResponsive();
  const { confirmLeave } = useNavigation();
  const twoColumns = breakpoint === 'expanded';

  const [sourceDecks, setSourceDecks] = useState<DeckMeta[]>([]);
  //-- The decks this one is built from, in order, and those loaded so far.
  const [sourceIds, setSourceIds] = useState<string[]>([]);
  const [loaded, setLoaded] = useState<Record<string, DeckDetail>>({});
  //-- A source waiting on "drop what you picked from it?".
  const [removingSource, setRemovingSource] = useState<DeckMeta | null>(null);

  const [title, setTitle] = useState('');
  const [query, setQuery] = useState('');
  //-- Phone: lessons opened by hand (they start folded: a course can have
  //-- dozens, each with up to a hundred kanji). Desktop: the one shown.
  const [openLessons, setOpenLessons] = useState<Set<string>>(new Set());
  const [activeLesson, setActiveLesson] = useState<string | null>(null);
  //-- With several sources: the decks folded away by hand. They start open;
  //-- folding one keeps what was picked from it.
  const [foldedDecks, setFoldedDecks] = useState<Set<string>>(new Set());
  //-- The kanji whose words are open in the word picker, and whether it is
  //-- KanjiBase's: from a course, or with words taken from KanjiBase.
  const [wordsOf, setWordsOf] = useState<KanjiEntry | null>(null);
  const [wordsFromKanjiBase, setWordsFromKanjiBase] = useState(false);

  //-- The deck's own lessons, and whether the dialog naming them is open.
  const [built, setBuilt] = useState<BuiltLessons>(NO_LESSONS);
  const [lessonsOpen, setLessonsOpen] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(editDeckId ?? null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const sources = useMemo(
    () => sourceIds.map((id) => loaded[id]).filter((deck): deck is DeckDetail => Boolean(deck)),
    [sourceIds, loaded],
  );
  const entries: KanjiEntry[] = useMemo(() => sources.flatMap((deck) => deck.entries), [sources]);
  const selection = useDeckSelection(entries);
  const { reset } = selection;

  //-- The deck as last saved (or as it starts): leaving with anything else
  //-- loses work. Unknown while a saved deck is still loading.
  const [baseline, setBaseline] = useState<string | null>(editDeckId ? null : UNTOUCHED);
  const lessonsNow = useMemo(() => lessonsPayload(built), [built]);
  const current = signatureOf(selection.picks(sourceIds), title, lessonsNow);
  useUnsavedChanges(baseline !== null && current !== baseline && !saving);

  // --- loading -------------------------------------------------------------
  const refreshDeckList = useCallback(async (signal?: AbortSignal) => {
    const decks = await listDecks(signal);
    // `can_be_source` is "owns its own kanji and words" — library decks and
    // your own imports. A custom deck is never a source, which is what keeps
    // every custom deck one step from its content: no chains, no loops.
    setSourceDecks(decks.filter((deck) => deck.can_be_source));
    return decks;
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const decks = await refreshDeckList(controller.signal);
        const available = decks.filter((deck) => deck.can_be_source);
        if (available.length === 0) throw new ApiError(t('home.noDecks'), 404);

        // Editing reopens the deck's own sources so the selections line up.
        let starting = [available[0].id];
        if (editDeckId) {
          const saved = await fetchCustomDeck(editDeckId, controller.signal);
          const picks =
            saved.sources ??
            (saved.deck.source_deck_id
              ? [{ deck_id: saved.deck.source_deck_id, kanji: saved.kanji, vocab_ids: saved.vocab_ids }]
              : []);
          if (picks.length > 0) starting = picks.map((pick) => pick.deck_id);
          const savedLessons = fromSaved(saved.lessons);
          setTitle(saved.deck.title);
          reset(picks);
          setBuilt(savedLessons);
          setBaseline(signatureOf(picks, saved.deck.title, lessonsPayload(savedLessons)));
        }
        setSourceIds(starting);
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('decks.loadFailed'));
        setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [editDeckId, refreshDeckList, reset]);

  // Each source is fetched once, when it is first chosen.
  useEffect(() => {
    const missing = sourceIds.filter((id) => !loaded[id]);
    if (missing.length === 0) {
      if (sourceIds.length > 0) setLoading(false);
      return;
    }
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      try {
        const fetched = await Promise.all(missing.map((id) => fetchDeck(id, controller.signal)));
        if (controller.signal.aborted) return;
        setLoaded((current) => {
          const next = { ...current };
          missing.forEach((id, index) => {
            next[id] = fetched[index];
          });
          return next;
        });
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('decks.loadFailed'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [sourceIds, loaded]);

  const toggleSource = (deck: DeckMeta) => {
    if (!sourceIds.includes(deck.id)) {
      setSourceIds((current) => [...current, deck.id]);
      return;
    }
    // Taking a source away drops what was picked from it, so ask first.
    if (selection.hasPicksFrom(deck.id)) setRemovingSource(deck);
    else setSourceIds((current) => current.filter((id) => id !== deck.id));
  };

  const removeSource = (deck: DeckMeta) => {
    selection.dropSource(deck.id);
    setSourceIds((current) => current.filter((id) => id !== deck.id));
  };

  //-- The deck search: every deck that can be built from, found by its name,
  //-- its counts or "yours". A change adds a deck or takes one out, and taking
  //-- one out asks first, as above.
  const sourceOptions = useMemo(
    () =>
      sourceDecks.map((deck) => ({
        value: deck.id,
        label: titleOf(deck, meaningLanguage),
        hint: [
          t('decks.lessonCounts', { kanji: deck.kanji_count, words: deck.vocab_count }),
          deck.is_owner ? t('home.yours') : null,
        ]
          .filter(Boolean)
          .join(' · '),
      })),
    [sourceDecks, t, meaningLanguage],
  );
  const changeSources = (ids: string[]) => {
    const changed = [
      ...ids.filter((id) => !sourceIds.includes(id)),
      ...sourceIds.filter((id) => !ids.includes(id)),
    ];
    for (const id of changed) {
      const deck = sourceDecks.find((item) => item.id === id);
      if (deck) toggleSource(deck);
    }
  };

  // --- lessons and search --------------------------------------------------
  const needle = query.trim().toLowerCase();
  const searching = needle.length > 0;
  const wordMatches = useCallback(
    (item: VocabItem) =>
      item.surface.includes(needle) ||
      item.reading.includes(needle) ||
      meaningOf(item, meaningLanguage).toLowerCase().includes(needle),
    [needle, meaningLanguage],
  );
  const kanjiMatches = useCallback(
    (entry: KanjiEntry) =>
      entry.kanji.includes(needle) ||
      entry.onyomi.some((r) => r.toLowerCase().includes(needle)) ||
      entry.kunyomi.some((r) => r.toLowerCase().includes(needle)) ||
      // Its KanjiBase tags, as written (jlpt:N5) or as shown (JLPT N5).
      (entry.tags ?? []).some(
        (tag) => tag.toLowerCase().includes(needle) || tagName(tag, t).toLowerCase().includes(needle),
      ) ||
      entry.vocab.some(wordMatches),
    [needle, wordMatches, t],
  );

  // A lesson's checkbox acts on the whole lesson even while a search narrows
  // what is shown under it; the shown groups are only for display.
  const views: SourceView[] = useMemo(
    () =>
      sources.map((deck) => {
        const groups = lessonGroups(deck);
        if (!searching) return { deck, groups, shown: groups };
        const shown = groups
          .map((group) => {
            const kanaWords = group.kana ? group.kana.vocab.filter(wordMatches) : [];
            return {
              ...group,
              kana: group.kana && kanaWords.length > 0 ? { ...group.kana, vocab: kanaWords } : null,
              kanji: group.kanji.filter(kanjiMatches),
            };
          })
          .filter((group) => group.kana !== null || group.kanji.length > 0);
        return { deck, groups, shown };
      }),
    [sources, searching, wordMatches, kanjiMatches],
  );

  // "{shown} of {total} kanji": the kana section is not a kanji.
  const kanjiTotal = useMemo(
    () => views.reduce((sum, view) => sum + new Set(view.groups.flatMap((g) => g.kanji.map((e) => e.kanji))).size, 0),
    [views],
  );
  const kanjiShown = useMemo(
    () => views.reduce((sum, view) => sum + new Set(view.shown.flatMap((g) => g.kanji.map((e) => e.kanji))).size, 0),
    [views],
  );
  const nothingShown = sources.length > 0 && views.every((view) => view.shown.length === 0);

  // Desktop: the lesson on the right. The first one until another is chosen.
  const firstGroup = views.find((view) => view.groups.length > 0);
  const active =
    views.flatMap((view) => view.groups.map((group) => ({ view, group }))).find(
      ({ view, group }) => groupId(view.deck, group) === activeLesson,
    ) ?? (firstGroup ? { view: firstGroup, group: firstGroup.groups[0] } : null);

  const toggleLessonOpen = (key: string) => setOpenLessons((current) => toggled(current, key));
  const toggleDeckFolded = (id: string) => setFoldedDecks((current) => toggled(current, id));

  /** A lesson's name; a deck without lessons is one group with none. */
  const groupName = (deck: DeckDetail, group: LessonGroup) =>
    (group.lesson ? lessonNameOf(group.lesson, meaningLanguage) : null) ??
    ((deck.lessons ?? []).length > 0 && group.key === NO_LESSON ? t('lessons.notInLesson') : t('decks.wholeDeck'));
  const hasLessons = (deck: DeckDetail) => (deck.lessons ?? []).length > 0;

  // --- the deck's own lessons ------------------------------------------------
  const ownLessons = built.lessons.length > 0;
  const sizes = useMemo(() => lessonSizes(built, selection.inDeck), [built, selection.inDeck]);

  /**
   * What a lesson menu acts on: the part of these the deck has, or all of
   * them while it has none (choosing a lesson then picks them).
   */
  const lessonTarget = (list: KanjiEntry[]): { target: LessonTarget; picked: boolean } => {
    const kanji = list.filter((entry) => !isKanaEntry(entry)).map((entry) => entry.kanji);
    const words = list.filter(isKanaEntry).flatMap((entry) => entry.vocab.map((item) => item.id));
    const target = {
      kanji: kanji.filter((character) => selection.inDeck.kanji.has(character)),
      words: words.filter((id) => selection.inDeck.words.has(id)),
    };
    const picked = target.kanji.length + target.words.length > 0;
    return { target: picked ? target : { kanji, words }, picked };
  };
  const putInLesson = (list: KanjiEntry[], key: string | null) => {
    const { target, picked } = lessonTarget(list);
    if (key !== null && !picked) selection.toggle(list);
    setBuilt((current) => assign(current, target, key));
  };
  /** A lesson menu's props for these entries. */
  const lessonMenu = (list: KanjiEntry[]) => ({
    lessons: built.lessons,
    value: lessonOf(built, lessonTarget(list).target),
    onChange: (key: string | null) => putInLesson(list, key),
    onEdit: () => setLessonsOpen(true),
  });

  // --- actions -------------------------------------------------------------
  const startNew = () =>
    confirmLeave(() => {
      setEditingId(null);
      setTitle('');
      selection.clear();
      setBuilt(NO_LESSONS);
      setBaseline(UNTOUCHED);
      setNotice(null);
      setError(null);
    });

  const save = async () => {
    if (sourceIds.length === 0) return;
    setError(null);
    setNotice(null);

    if (!title.trim()) {
      setError(t('decks.needName'));
      return;
    }
    if (selection.isEmpty) {
      setError(t('decks.needSelection'));
      return;
    }

    setSaving(true);
    try {
      // Sources nothing was picked from are left out: they add nothing.
      const picks = selection
        .picks(sourceIds)
        .filter((pick) => pick.kanji.length > 0 || pick.vocab_ids.length > 0);
      const sent = lessonsNow;
      const payload = { title: title.trim(), sources: picks, lessons: sent };
      const saved = editingId
        ? await updateCustomDeck(editingId, payload)
        : await createCustomDeck(payload);

      setEditingId(saved.deck.id);
      // A new lesson's made-up key becomes the one the server gave it.
      setBuilt((current) => withSavedKeys(current, sent, saved.lessons ?? []));
      setBaseline(signatureOf(picks, payload.title, sentWithSavedKeys(sent, saved.lessons ?? [])));
      await refreshDeckList();
      setNotice(t('decks.savedAs', { title: saved.deck.title, count: saved.deck.vocab_count }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSaving(false);
    }
  };

  if (loading && sources.length === 0) {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          {error ? (
            <Banner tone="error">{error}</Banner>
          ) : (
            <>
              <ActivityIndicator size="large" color={palette.primary} />
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('common.loading')}</Text>
            </>
          )}
        </View>
      </Screen>
    );
  }

  // --- pieces --------------------------------------------------------------
  /** A lesson's checkbox, name and counts. `onPress` opens it (or folds it). */
  const lessonHeader = (
    view: SourceView,
    group: LessonGroup,
    options: { onPress?: () => void; open?: boolean; current?: boolean; nav?: boolean },
  ) => {
    const all = groupEntries(group);
    const picked = all.reduce((sum, entry) => sum + selection.selectedCountFor(entry), 0);
    const name = groupName(view.deck, group);
    return (
      <View
        key={groupId(view.deck, group)}
        style={[
          styles.lessonHeader,
          options.nav ? styles.navRow : { borderBottomColor: palette.border, borderBottomWidth: 1 },
          options.current && { backgroundColor: palette.primarySoft },
        ]}
      >
        {/* The checkbox takes the whole lesson; the rest opens it. */}
        <Pressable
          accessibilityRole="checkbox"
          accessibilityLabel={name}
          accessibilityState={{ checked: selection.stateOf(all) === 'checked' }}
          onPress={() => selection.toggle(all)}
          hitSlop={6}
        >
          <Checkbox state={selection.stateOf(all)} size={options.nav ? 18 : 22} />
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityState={options.open === undefined ? { selected: options.current } : { expanded: options.open }}
          onPress={options.onPress}
          disabled={!options.onPress}
          style={styles.lessonToggle}
        >
          <View style={styles.lessonText}>
            <Text style={[options.nav ? styles.navTitle : styles.lessonTitle, { color: palette.text }]}>{name}</Text>
            <Text style={[styles.lessonCounts, { color: palette.textMuted }]}>
              {t('decks.lessonCounts', { kanji: group.kanji.length, words: groupWordCount(group) })}
              {picked > 0 ? ` · ${t('decks.lessonPicked', { count: picked })}` : ''}
            </Text>
          </View>
          {options.open !== undefined ? (
            <Text style={[styles.chevron, { color: palette.textMuted }]}>{options.open ? '▲' : '▼'}</Text>
          ) : null}
        </Pressable>
      </View>
    );
  };

  /** A lesson's contents: its words without kanji, then its kanji. */
  const lessonBody = (view: SourceView, group: LessonGroup) => (
    <View style={styles.lessonBody}>
      {ownLessons ? (
        <View style={styles.inLesson}>
          <Text style={[styles.lessonCounts, { color: palette.textMuted }]}>{t('decks.groupInLesson')}</Text>
          <LessonMenu
            {...lessonMenu(groupEntries(group))}
            label={t('lessons.lessonOf', { what: groupName(view.deck, group) })}
            variant="chip"
          />
        </View>
      ) : null}
      {group.kana ? (
        <View style={[styles.kanaBlock, { borderColor: palette.border, backgroundColor: palette.surface }]}>
          <View style={styles.kanaHead}>
            <Pressable
              accessibilityRole="checkbox"
              accessibilityLabel={t('decks.kanaGroup')}
              accessibilityState={{ checked: selection.stateOf([group.kana]) === 'checked' }}
              onPress={() => selection.toggle([group.kana!])}
              hitSlop={6}
            >
              <Checkbox state={selection.stateOf([group.kana])} size={20} />
            </Pressable>
            <Text style={[styles.kanaTitle, { color: palette.text }]}>{t('decks.kanaGroup')}</Text>
            <Text style={[styles.lessonCounts, { color: palette.textMuted }]}>
              {t('decks.wordCount', {
                count: selection.selectedCountFor(group.kana),
                total: group.kana.vocab.length,
              })}
            </Text>
            {ownLessons ? (
              <LessonMenu
                {...lessonMenu([group.kana])}
                label={t('lessons.lessonOf', { what: t('decks.kanaGroup') })}
                variant="chip"
              />
            ) : null}
          </View>
          <WordChecklist
            words={group.kana.vocab}
            isSelected={selection.isVocabSelected}
            onToggle={(item) => selection.toggleVocab(group.kana!, item)}
            columns={width >= 720 ? 2 : 1}
          />
        </View>
      ) : null}
      {group.kanji.length > 0 ? (
        <View style={styles.grid}>
          {group.kanji.map((entry) => (
            <KanjiTile
              key={`${groupId(view.deck, group)}:${entry.kanji}`}
              entry={entry}
              picked={selection.selectedCountFor(entry)}
              onToggle={() => selection.toggle([entry])}
              lesson={ownLessons ? lessonMenu([entry]) : undefined}
              onOpenWords={() => {
                setWordsOf(entry);
                setWordsFromKanjiBase(
                  view.deck.kind === 'library' || entry.vocab.some((item) => Boolean(item.kb_entity_id)),
                );
              }}
            />
          ))}
        </View>
      ) : null}
    </View>
  );

  const sourcesAndSearch = (
    <>
      {sourceDecks.length > 1 ? (
        <View style={styles.sourceRow}>
          <SearchSelect
            label={t('decks.builtFrom')}
            options={sourceOptions}
            selected={sourceIds}
            onChange={changeSources}
            placeholder={t('decks.sourcesPlaceholder')}
            searchPlaceholder={t('select.searchDecks')}
            noMatches={t('select.noMatches')}
            removeLabel={(name) => t('select.remove', { name })}
            disabled={saving}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('decks.sourcesHint')}</Text>
        </View>
      ) : null}
      <TextField
        label={t('decks.search')}
        value={query}
        onChangeText={setQuery}
        placeholder={t('decks.searchPlaceholder')}
        autoCapitalize="none"
      />
      <Text style={[styles.muted, { color: palette.textMuted }]}>
        {t('decks.shown', { shown: kanjiShown, total: kanjiTotal })}
      </Text>
    </>
  );

  const sourceTitle = (deck: DeckDetail) =>
    sources.length > 1 ? (
      <Text style={[styles.sourceTitle, { color: palette.text }]}>{titleOf(deck, meaningLanguage)}</Text>
    ) : null;

  /**
   * Several sources: a deck's title, counts and what is picked from it,
   * folding the deck away (on a phone its lessons and kanji, on a desktop its
   * list of lessons). What is picked stays picked while it is folded.
   */
  const deckHeader = (deck: DeckDetail, folded: boolean) => {
    const kanji = deck.entries.filter((entry) => !isKanaEntry(entry)).length;
    const words = deck.entries.reduce((sum, entry) => sum + entry.vocab.length, 0);
    const picked = deck.entries.reduce((sum, entry) => sum + selection.selectedCountFor(entry), 0);
    return (
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={titleOf(deck, meaningLanguage)}
        accessibilityState={{ expanded: !folded }}
        // react-native-web writes only this one to the page (as KanjiGrid does).
        aria-expanded={!folded}
        onPress={() => toggleDeckFolded(deck.id)}
        style={[styles.deckHeader, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}
      >
        <View style={styles.lessonText}>
          <Text style={[styles.deckTitle, { color: palette.text }]}>{titleOf(deck, meaningLanguage)}</Text>
          <Text style={[styles.lessonCounts, { color: palette.textMuted }]}>
            {t('decks.lessonCounts', { kanji, words })}
            {picked > 0 ? ` · ${t('decks.lessonPicked', { count: picked })}` : ''}
          </Text>
        </View>
        <Text style={[styles.chevron, { color: palette.textMuted }]}>{folded ? '▼' : '▲'}</Text>
      </Pressable>
    );
  };

  /** Every lesson with a match, each opened: what a search shows. */
  const searchResults = views.map((view) =>
    view.shown.length > 0 ? (
      <View key={view.deck.id} style={styles.deckList}>
        {sourceTitle(view.deck)}
        {view.shown.map((group) => {
          const whole = view.groups.find((g) => g.key === group.key) ?? group;
          return (
            <View key={groupId(view.deck, group)} style={styles.lessonSection}>
              {hasLessons(view.deck) ? lessonHeader(view, whole, {}) : null}
              {lessonBody(view, group)}
            </View>
          );
        })}
      </View>
    ) : null,
  );

  return (
    <Screen
      wide={twoColumns}
      footer={
        sources.length > 0 ? (
          <BuilderBar
            wide={isWide}
            title={title}
            onTitleChange={setTitle}
            words={selection.totalWords}
            kanji={selection.touchedKanji}
            onSelectAll={selection.selectAll}
            onClear={selection.clear}
            lessonCount={built.lessons.length}
            onLessons={() => setLessonsOpen(true)}
            editing={editingId !== null}
            saving={saving}
            onSave={save}
            onStartNew={startNew}
            message={error ? { tone: 'error', text: error } : notice ? { tone: 'success', text: notice } : null}
          />
        ) : null
      }
    >
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>
          {editingId ? t('decks.editDeck') : t('decks.newDeck')}
        </Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('decks.subtitle')}</Text>
      </View>

      {/* The name lives in the bar where there is room; on a phone, here. */}
      {!isWide ? (
        <TextField
          label={t('decks.deckName')}
          value={title}
          onChangeText={setTitle}
          placeholder={t('decks.deckNamePlaceholder')}
          editable={!saving}
        />
      ) : null}

      {sourceIds.length === 0 ? <Banner>{t('decks.pickSource')}</Banner> : null}

      {twoColumns ? (
        <View style={styles.columns}>
          <View style={styles.side}>
            <Card>
              <View style={styles.sideCard}>{sourcesAndSearch}</View>
            </Card>
            {!searching
              ? views.map((view) => {
                  if (view.groups.length === 0) return null;
                  // As on a phone: with several sources each deck folds away,
                  // and the lesson open on the right stays open.
                  const foldable = sources.length > 1;
                  const folded = foldable && foldedDecks.has(view.deck.id);
                  return (
                    <View key={view.deck.id} style={styles.nav}>
                      {foldable ? deckHeader(view.deck, folded) : null}
                      {folded
                        ? null
                        : view.groups.map((group) =>
                            lessonHeader(view, group, {
                              nav: true,
                              current: active?.group === group,
                              onPress: () => setActiveLesson(groupId(view.deck, group)),
                            }),
                          )}
                    </View>
                  );
                })
              : null}
          </View>
          <View style={styles.main}>
            {searching ? (
              searchResults
            ) : active ? (
              <View style={styles.lessonSection}>
                {sources.length > 1 ? (
                  <Text style={[styles.muted, { color: palette.textMuted }]}>{titleOf(active.view.deck, meaningLanguage)}</Text>
                ) : null}
                {lessonHeader(active.view, active.group, {})}
                {lessonBody(active.view, active.group)}
              </View>
            ) : null}
            {nothingShown ? <Banner>{t('decks.noMatch', { query })}</Banner> : null}
          </View>
        </View>
      ) : (
        <View style={styles.section}>
          <Card>
            <View style={styles.sideCard}>{sourcesAndSearch}</View>
          </Card>
          {searching
            ? searchResults
            : views.map((view) => {
                // One source needs no fold: there is nothing below it to reach.
                const foldable = sources.length > 1;
                const folded = foldable && foldedDecks.has(view.deck.id);
                return (
                  <View key={view.deck.id} style={styles.deckList}>
                    {foldable ? deckHeader(view.deck, folded) : null}
                    {folded
                      ? null
                      : view.groups.map((group) => {
                          if (!hasLessons(view.deck)) {
                            return <View key={groupId(view.deck, group)}>{lessonBody(view, group)}</View>;
                          }
                          const key = groupId(view.deck, group);
                          const open = openLessons.has(key);
                          return (
                            <View key={key} style={styles.lessonSection}>
                              {lessonHeader(view, group, { open, onPress: () => toggleLessonOpen(key) })}
                              {open ? lessonBody(view, group) : null}
                            </View>
                          );
                        })}
                  </View>
                );
              })}
          {nothingShown ? <Banner>{t('decks.noMatch', { query })}</Banner> : null}
        </View>
      )}

      <WordPickerDialog
        entry={wordsOf}
        fromKanjiBase={wordsFromKanjiBase}
        isSelected={selection.isVocabSelected}
        onToggleWord={(item) => wordsOf && selection.toggleVocab(wordsOf, item)}
        onToggleAll={() => wordsOf && selection.toggle([wordsOf])}
        onClose={() => setWordsOf(null)}
      />
      <BuilderLessonsDialog
        visible={lessonsOpen}
        lessons={built.lessons}
        sizes={sizes}
        onChange={(lessons) => setBuilt((current) => setLessons(current, lessons))}
        onRemove={(key) =>
          setBuilt((current) => setLessons(current, current.lessons.filter((lesson) => lesson.key !== key)))
        }
        onClose={() => setLessonsOpen(false)}
      />
      <ConfirmDialog
        visible={removingSource !== null}
        title={t('decks.removeSourceTitle')}
        message={t('decks.removeSourceConfirm', { title: removingSource ? titleOf(removingSource, meaningLanguage) : '' })}
        confirmLabel={t('decks.removeSource')}
        destructive
        onCancel={() => setRemovingSource(null)}
        onConfirm={() => {
          const target = removingSource;
          setRemovingSource(null);
          if (target) removeSource(target);
        }}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  centered: {
    alignItems: 'center',
    gap: spacing.lg,
  },
  titleBlock: {
    gap: spacing.xs,
  },
  pageTitle: {
    fontSize: 28,
    fontWeight: '800',
    letterSpacing: -0.5,
  },
  section: {
    gap: spacing.md,
  },
  columns: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.xl,
  },
  side: { width: 320, gap: spacing.lg },
  sideCard: { gap: spacing.md },
  main: { flex: 1, minWidth: 0, gap: spacing.lg },
  nav: { gap: 2 },
  navRow: { borderRadius: radius.md, paddingHorizontal: spacing.sm },
  lessonSection: { gap: spacing.md },
  lessonHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: spacing.sm,
  },
  lessonToggle: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  lessonText: { flex: 1, gap: 1 },
  lessonTitle: { fontSize: 17, fontWeight: '700' },
  navTitle: { fontSize: 15, fontWeight: '700' },
  lessonCounts: { fontSize: 12 },
  lessonBody: { gap: spacing.md },
  inLesson: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: spacing.sm },
  kanaBlock: {
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.sm,
    gap: spacing.xs,
  },
  kanaHead: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: spacing.sm,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
  },
  kanaTitle: { fontSize: 15, fontWeight: '700', flexGrow: 1 },
  // Centred, so the space a row of tiles leaves over is split on both sides
  // instead of gathering on the right.
  grid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.sm },
  sourceTitle: { fontSize: 17, fontWeight: '800', marginTop: spacing.sm },
  deckHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginTop: spacing.sm,
    paddingVertical: spacing.sm,
    paddingLeft: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
  },
  deckTitle: { fontSize: 17, fontWeight: '800' },
  hint: { fontSize: 13, lineHeight: 19 },
  chevron: { marginLeft: 'auto', fontSize: 11, paddingHorizontal: spacing.md },
  deckList: {
    gap: spacing.md,
  },
  sourceRow: {
    gap: spacing.sm,
  },
  muted: {
    fontSize: 14,
    lineHeight: 21,
  },
});
