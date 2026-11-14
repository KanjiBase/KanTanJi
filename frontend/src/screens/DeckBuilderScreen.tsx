import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import {
  createCustomDeck,
  deleteDeck,
  fetchCustomDeck,
  fetchDeck,
  listDecks,
  updateCustomDeck,
} from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import ConfirmDialog from '../components/ConfirmDialog';
import KanjiPicker from '../components/KanjiPicker';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { sectionKey, useDeckSelection } from '../hooks/useDeckSelection';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { meaningOf } from '../lib/meaning';
import { isKanaEntry } from '../offline/kana';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { DeckDetail, DeckMeta, KanjiEntry, Lesson } from '../types';

type Props = {
  /** Opens the builder on an existing custom deck for editing. */
  editDeckId?: string;
};

export default function DeckBuilderScreen({ editDeckId }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();

  const [sourceDecks, setSourceDecks] = useState<DeckMeta[]>([]);
  //-- The decks this one is built from, in order, and those loaded so far.
  const [sourceIds, setSourceIds] = useState<string[]>([]);
  const [loaded, setLoaded] = useState<Record<string, DeckDetail>>({});
  //-- A source waiting on "drop what you picked from it?".
  const [removingSource, setRemovingSource] = useState<DeckMeta | null>(null);

  const [title, setTitle] = useState('');
  const [query, setQuery] = useState('');
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  //-- Course lessons opened by hand. They start folded: a course can have
  //-- dozens of lessons, each with up to a hundred kanji.
  const [openLessons, setOpenLessons] = useState<Set<string>>(new Set());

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
          setTitle(saved.deck.title);
          reset(picks);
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

  // --- filtering -----------------------------------------------------------
  const matches = useCallback(
    (entry: KanjiEntry) => {
      const needle = query.trim().toLowerCase();
      if (!needle) return true;
      return (
        (!isKanaEntry(entry) && entry.kanji.includes(needle)) ||
        entry.onyomi.some((r) => r.toLowerCase().includes(needle)) ||
        entry.kunyomi.some((r) => r.toLowerCase().includes(needle)) ||
        entry.vocab.some(
          (item) =>
            item.surface.includes(needle) ||
            item.reading.includes(needle) ||
            meaningOf(item, meaningLanguage).toLowerCase().includes(needle),
        )
      );
    },
    [query, meaningLanguage],
  );
  const visibleCount = useMemo(() => entries.filter(matches).length, [entries, matches]);
  // "kanji shown" counts kanji: the kana section is a row, not a kanji.
  const kanjiTotal = useMemo(() => entries.filter((entry) => !isKanaEntry(entry)).length, [entries]);
  const kanjiShown = useMemo(
    () => entries.filter((entry) => !isKanaEntry(entry) && matches(entry)).length,
    [entries, matches],
  );

  // Per source, and within a course lesson by lesson. A lesson's checkbox acts
  // on the whole lesson even while a search narrows what is shown under it.
  const groups = useMemo(
    () =>
      sources.map((deck) => {
        const visible = deck.entries.filter(matches);
        const lessons = deck.lessons ?? [];
        const keys = new Set(lessons.map((lesson) => lesson.key));
        // Kanji in no lesson (and a personal deck's words without kanji,
        // which are filed word by word) come last, under "Not in a lesson".
        const loose = (entry: KanjiEntry) => !entry.lesson || !keys.has(entry.lesson);
        const sections =
          lessons.length === 0
            ? [{ key: `${deck.id}:all`, lesson: null as Lesson | null, entries: visible, lessonEntries: deck.entries }]
            : [
                ...lessons.map((lesson) => ({
                  key: `${deck.id}:${lesson.key}`,
                  lesson: lesson as Lesson | null,
                  entries: visible.filter((entry) => entry.lesson === lesson.key),
                  lessonEntries: deck.entries.filter((entry) => entry.lesson === lesson.key),
                })),
                {
                  key: `${deck.id}:*none`,
                  lesson: { key: '*none', name: t('lessons.notInLesson'), kanji: [] } as Lesson | null,
                  entries: visible.filter(loose),
                  lessonEntries: deck.entries.filter(loose),
                },
              ].filter((section) => section.entries.length > 0);
        return { deck, sections, visible: visible.length };
      }),
    [sources, matches, t],
  );

  const toggleLessonOpen = (key: string) =>
    setOpenLessons((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  // A search opens every lesson with a match, so nothing found stays hidden.
  const searching = query.trim().length > 0;

  const toggleExpanded = (key: string) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  // --- actions -------------------------------------------------------------
  const startNew = () => {
    setEditingId(null);
    setTitle('');
    selection.clear();
    setNotice(null);
    setError(null);
  };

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
      const payload = { title: title.trim(), sources: picks };
      const saved = editingId
        ? await updateCustomDeck(editingId, payload)
        : await createCustomDeck(payload);

      setEditingId(saved.deck.id);
      await refreshDeckList();
      setNotice(t('decks.savedAs', { title: saved.deck.title, count: saved.deck.vocab_count }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSaving(false);
    }
  };

  //-- The deck waiting on a "are you sure"; deleting one is not undoable.
  const [deleting, setDeleting] = useState<DeckMeta | null>(null);

  const remove = async (deck: DeckMeta) => {
    setError(null);
    try {
      await deleteDeck(deck.id);
      if (editingId === deck.id) startNew();
      await refreshDeckList();
      setNotice(t('decks.deleted', { title: deck.title }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  };

  if (loading && sources.length === 0) {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={palette.primary} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('common.loading')}</Text>
        </View>
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('decks.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {t('decks.subtitle')}
        </Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}


      <Card>
        <View style={styles.builderHead}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {editingId ? t('decks.editDeck') : t('decks.newDeck')}
          </Text>

          <TextField
            label={t('decks.deckName')}
            value={title}
            onChangeText={setTitle}
            placeholder={t('decks.deckNamePlaceholder')}
            editable={!saving}
          />

          {sourceDecks.length > 1 ? (
            <View style={styles.sourceRow}>
              <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>{t('decks.builtFrom')}</Text>
              <View style={styles.chips}>
                {sourceDecks.map((deck) => {
                  const active = sourceIds.includes(deck.id);
                  return (
                    <Pressable
                      key={deck.id}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: active }}
                      onPress={() => toggleSource(deck)}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? palette.primarySoft : palette.surfaceAlt,
                          borderColor: active ? palette.primary : palette.border,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.chipText,
                          { color: active ? palette.primary : palette.textMuted },
                        ]}
                      >
                        {active ? '✓ ' : ''}
                        {deck.title}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
              <Text style={[styles.hint, { color: palette.textMuted }]}>{t('decks.sourcesHint')}</Text>
            </View>
          ) : null}

          <View style={[styles.summary, { backgroundColor: palette.surfaceAlt }]}>
            <View>
              <Text style={[styles.summaryValue, { color: palette.text }]}>
                {t('decks.wordsSelected', { count: selection.totalWords })}
              </Text>
              <Text style={[styles.summaryLabel, { color: palette.textMuted }]}>
                {t('decks.acrossKanji', { count: selection.touchedKanji })}
              </Text>
            </View>
            <View style={styles.summaryActions}>
              <Button label={t('decks.selectAll')} variant="ghost" onPress={selection.selectAll} />
              <Button label={t('decks.clear')} variant="ghost" onPress={selection.clear} />
            </View>
          </View>

          <View style={styles.saveRow}>
            <Button
              label={editingId ? t('decks.saveChanges') : t('decks.create')}
              onPress={save}
              loading={saving}
              disabled={selection.isEmpty}
              fullWidth={!isWide}
            />
            {editingId ? (
              <>
                <Button
                  label={t('decks.practiseIt')}
                  variant="secondary"
                  onPress={() => navigate('quiz', { deckId: editingId })}
                  fullWidth={!isWide}
                />
                <Button
                  label={t('decks.startNew')}
                  variant="ghost"
                  onPress={startNew}
                  fullWidth={!isWide}
                />
              </>
            ) : null}
          </View>
        </View>
      </Card>

      <View style={styles.section}>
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

        {sourceIds.length === 0 ? <Banner>{t('decks.pickSource')}</Banner> : null}

        {/* One block per source. A course deck is shown lesson by lesson, each
            with a checkbox for the whole lesson; any other deck is one list. */}
        {groups.map(({ deck, sections, visible }) => (
          <View key={deck.id} style={styles.deckList}>
            {sources.length > 1 ? (
              <Text style={[styles.sourceTitle, { color: palette.text }]}>{deck.title}</Text>
            ) : null}
            {sections.map((section) => {
              const open = !section.lesson || searching || openLessons.has(section.key);
              return (
                <View key={section.key} style={styles.lessonSection}>
                  {section.lesson ? (
                    <View style={[styles.lessonHeader, { borderBottomColor: palette.border }]}>
                      {/* The checkbox takes the whole lesson; the rest of the
                          row folds it open or shut. */}
                      <Pressable
                        accessibilityRole="checkbox"
                        accessibilityLabel={section.lesson.name}
                        accessibilityState={{ checked: selection.lessonState(section.lessonEntries) === 'checked' }}
                        onPress={() => selection.toggleLesson(section.lessonEntries)}
                        hitSlop={6}
                      >
                        <Checkbox state={selection.lessonState(section.lessonEntries)} />
                      </Pressable>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityState={{ expanded: open }}
                        accessibilityHint={open ? t('decks.collapseLesson') : t('decks.expandLesson')}
                        disabled={searching}
                        onPress={() => toggleLessonOpen(section.key)}
                        style={styles.lessonToggle}
                      >
                        <Text style={[styles.lessonTitle, { color: palette.text }]}>{section.lesson.name}</Text>
                        <Text style={[styles.muted, { color: palette.textMuted }]}>
                          {t('decks.lessonKanji', { count: section.lessonEntries.length })}
                        </Text>
                        <Text style={[styles.chevron, { color: palette.textMuted }]}>{open ? '▲' : '▼'}</Text>
                      </Pressable>
                    </View>
                  ) : null}
                  {open
                    ? section.entries.map((entry) => {
                        const key = sectionKey(deck.id, entry.kanji);
                        return (
                          <KanjiPicker
                            key={key}
                            entry={entry}
                            expanded={expanded.has(key)}
                            onToggleExpanded={() => toggleExpanded(key)}
                            selectedCount={selection.selectedCountFor(entry)}
                            wholeSelected={selection.isKanjiSelected(entry)}
                            isVocabSelected={selection.isVocabSelected}
                            onToggleKanji={() => selection.toggleKanji(entry)}
                            onToggleVocab={(item) => selection.toggleVocab(entry, item)}
                          />
                        );
                      })
                    : null}
                </View>
              );
            })}
            {searching && visible === 0 && sources.length > 1 ? (
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('decks.noMatchHere')}</Text>
            ) : null}
          </View>
        ))}
        {sources.length > 0 && visibleCount === 0 ? (
          <Banner>{t('decks.noMatch', { query })}</Banner>
        ) : null}
      </View>
      <ConfirmDialog
        visible={removingSource !== null}
        title={t('decks.removeSourceTitle')}
        message={t('decks.removeSourceConfirm', { title: removingSource?.title ?? '' })}
        confirmLabel={t('decks.removeSource')}
        destructive
        onCancel={() => setRemovingSource(null)}
        onConfirm={() => {
          const target = removingSource;
          setRemovingSource(null);
          if (target) removeSource(target);
        }}
      />
      <ConfirmDialog
        visible={deleting !== null}
        title={t('decks.deleteTitle')}
        message={t('decks.deleteConfirm', { title: deleting?.title ?? '' })}
        confirmLabel={t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          const target = deleting;
          setDeleting(null);
          if (target) void remove(target);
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
  sectionTitle: {
    fontSize: 20,
    fontWeight: '700',
  },
  lessonSection: { gap: spacing.sm },
  lessonHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
  },
  lessonToggle: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  sourceTitle: { fontSize: 17, fontWeight: '800', marginTop: spacing.sm },
  hint: { fontSize: 13, lineHeight: 19 },
  lessonTitle: { fontSize: 16, fontWeight: '700', flexShrink: 1 },
  chevron: { marginLeft: 'auto', fontSize: 11, paddingHorizontal: spacing.lg },
  deckList: {
    gap: spacing.md,
  },
  savedDeck: {
    paddingVertical: spacing.lg,
  },
  savedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  savedRowStacked: {
    flexDirection: 'column',
    alignItems: 'stretch',
  },
  savedText: {
    gap: 2,
    flexShrink: 1,
  },
  savedTitle: {
    fontSize: 17,
    fontWeight: '700',
  },
  savedMeta: {
    fontSize: 13,
  },
  savedActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  builderHead: {
    gap: spacing.lg,
  },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  sourceRow: {
    gap: spacing.sm,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  chip: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  chipText: {
    fontSize: 14,
    fontWeight: '600',
  },
  summary: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  summaryValue: {
    fontSize: 20,
    fontWeight: '700',
  },
  summaryLabel: {
    fontSize: 13,
  },
  summaryActions: {
    flexDirection: 'row',
    gap: spacing.xs,
  },
  saveRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  muted: {
    fontSize: 14,
    lineHeight: 21,
  },
});
