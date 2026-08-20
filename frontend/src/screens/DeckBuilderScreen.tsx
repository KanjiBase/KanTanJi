import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import {
  createCustomDeck,
  deleteCustomDeck,
  fetchCustomDeck,
  fetchDeck,
  listDecks,
  updateCustomDeck,
} from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import KanjiPicker from '../components/KanjiPicker';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useDeckSelection } from '../hooks/useDeckSelection';
import { useResponsive } from '../hooks/useResponsive';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { DeckDetail, DeckMeta, KanjiEntry } from '../types';

type Props = {
  /** Opens the builder on an existing custom deck for editing. */
  editDeckId?: string;
};

export default function DeckBuilderScreen({ editDeckId }: Props) {
  const { palette } = useTheme();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();

  const [sourceDecks, setSourceDecks] = useState<DeckMeta[]>([]);
  const [myDecks, setMyDecks] = useState<DeckMeta[]>([]);
  const [source, setSource] = useState<DeckDetail | null>(null);
  const [sourceId, setSourceId] = useState<string | null>(null);

  const [title, setTitle] = useState('');
  const [query, setQuery] = useState('');
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const [editingId, setEditingId] = useState<string | null>(editDeckId ?? null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const entries: KanjiEntry[] = source?.entries ?? [];
  const selection = useDeckSelection(entries);
  const { reset } = selection;

  // --- loading -------------------------------------------------------------
  const refreshDeckList = useCallback(async (signal?: AbortSignal) => {
    const decks = await listDecks(signal);
    setSourceDecks(decks.filter((deck) => !deck.is_custom));
    setMyDecks(decks.filter((deck) => deck.is_custom));
    return decks;
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const decks = await refreshDeckList(controller.signal);
        const builtIn = decks.filter((deck) => !deck.is_custom);
        if (builtIn.length === 0) throw new ApiError('There are no decks to build from.', 404);

        // Editing reuses the deck's own source so the selections still line up.
        let startingSource = builtIn[0].id;
        if (editDeckId) {
          const saved = await fetchCustomDeck(editDeckId, controller.signal);
          startingSource = saved.deck.source_deck_id ?? startingSource;
          setTitle(saved.deck.title);
          reset(saved.kanji, saved.vocab_ids);
        }
        setSourceId(startingSource);
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : 'Could not load your decks.');
        setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [editDeckId, refreshDeckList, reset]);

  useEffect(() => {
    if (!sourceId) return;
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      try {
        setSource(await fetchDeck(sourceId, controller.signal));
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : 'Could not load that deck.');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [sourceId]);

  // --- filtering -----------------------------------------------------------
  const visibleEntries = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return entries;
    return entries.filter(
      (entry) =>
        entry.kanji.includes(needle) ||
        entry.onyomi.some((r) => r.toLowerCase().includes(needle)) ||
        entry.kunyomi.some((r) => r.toLowerCase().includes(needle)) ||
        entry.vocab.some(
          (item) =>
            item.surface.includes(needle) ||
            item.reading.includes(needle) ||
            item.imi.toLowerCase().includes(needle),
        ),
    );
  }, [entries, query]);

  const toggleExpanded = (kanji: string) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(kanji)) next.delete(kanji);
      else next.add(kanji);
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
    if (!sourceId) return;
    setError(null);
    setNotice(null);

    if (!title.trim()) {
      setError('Give the deck a name.');
      return;
    }
    if (selection.isEmpty) {
      setError('Pick at least one kanji or word to put in the deck.');
      return;
    }

    setSaving(true);
    try {
      const payload = {
        title: title.trim(),
        kanji: selection.kanji,
        vocabIds: selection.vocabIds,
      };
      const saved = editingId
        ? await updateCustomDeck(editingId, payload)
        : await createCustomDeck({ ...payload, sourceDeckId: sourceId });

      setEditingId(saved.deck.id);
      await refreshDeckList();
      setNotice(`Saved “${saved.deck.title}” — ${saved.deck.vocab_count} words.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save the deck.');
    } finally {
      setSaving(false);
    }
  };

  const remove = async (deck: DeckMeta) => {
    setError(null);
    try {
      await deleteCustomDeck(deck.id);
      if (editingId === deck.id) startNew();
      await refreshDeckList();
      setNotice(`Deleted “${deck.title}”.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete that deck.');
    }
  };

  const edit = async (deck: DeckMeta) => {
    setError(null);
    setNotice(null);
    try {
      const saved = await fetchCustomDeck(deck.id);
      setEditingId(deck.id);
      setTitle(saved.deck.title);
      reset(saved.kanji, saved.vocab_ids);
      if (saved.deck.source_deck_id) setSourceId(saved.deck.source_deck_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not open that deck.');
    }
  };

  if (loading && !source) {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={palette.primary} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>Loading the deck…</Text>
        </View>
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>Your decks</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          Pick whole kanji, individual words, or a mix of both — then practise just those.
        </Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {myDecks.length > 0 ? (
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>Saved decks</Text>
          <View style={styles.deckList}>
            {myDecks.map((deck) => (
              <Card key={deck.id} style={styles.savedDeck}>
                <View style={[styles.savedRow, !isWide && styles.savedRowStacked]}>
                  <View style={styles.savedText}>
                    <Text style={[styles.savedTitle, { color: palette.text }]}>
                      {deck.title}
                      {editingId === deck.id ? (
                        <Text style={{ color: palette.primary }}> · editing</Text>
                      ) : null}
                    </Text>
                    <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
                      {deck.vocab_count} words from {deck.kanji_count} kanji
                    </Text>
                  </View>
                  <View style={styles.savedActions}>
                    <Button
                      label="Practise"
                      onPress={() => navigate('quiz', { deckId: deck.id })}
                    />
                    <Button label="Edit" variant="secondary" onPress={() => edit(deck)} />
                    <Button label="Delete" variant="ghost" onPress={() => remove(deck)} />
                  </View>
                </View>
              </Card>
            ))}
          </View>
        </View>
      ) : null}

      <Card>
        <View style={styles.builderHead}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {editingId ? 'Edit deck' : 'New deck'}
          </Text>

          <TextField
            label="Deck name"
            value={title}
            onChangeText={setTitle}
            placeholder="e.g. Numbers and days"
            editable={!saving}
          />

          {sourceDecks.length > 1 ? (
            <View style={styles.sourceRow}>
              <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>Built from</Text>
              <View style={styles.chips}>
                {sourceDecks.map((deck) => {
                  const active = deck.id === sourceId;
                  return (
                    <Pressable
                      key={deck.id}
                      accessibilityRole="button"
                      accessibilityState={{ selected: active }}
                      // Changing the source invalidates the current picks.
                      onPress={() => {
                        setSourceId(deck.id);
                        selection.clear();
                      }}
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
                        {deck.title}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>
          ) : null}

          <View style={[styles.summary, { backgroundColor: palette.surfaceAlt }]}>
            <View>
              <Text style={[styles.summaryValue, { color: palette.text }]}>
                {selection.totalWords} words
              </Text>
              <Text style={[styles.summaryLabel, { color: palette.textMuted }]}>
                across {selection.touchedKanji} kanji
              </Text>
            </View>
            <View style={styles.summaryActions}>
              <Button label="Select all" variant="ghost" onPress={selection.selectAll} />
              <Button label="Clear" variant="ghost" onPress={selection.clear} />
            </View>
          </View>

          <View style={styles.saveRow}>
            <Button
              label={editingId ? 'Save changes' : 'Create deck'}
              onPress={save}
              loading={saving}
              disabled={selection.isEmpty}
              fullWidth={!isWide}
            />
            {editingId ? (
              <>
                <Button
                  label="Practise it"
                  variant="secondary"
                  onPress={() => navigate('quiz', { deckId: editingId })}
                  fullWidth={!isWide}
                />
                <Button
                  label="Start a new deck"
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
          label="Find a kanji or word"
          value={query}
          onChangeText={setQuery}
          placeholder="日, にち, pondělí…"
          autoCapitalize="none"
        />
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {visibleEntries.length} of {entries.length} kanji shown. Tap a row to open its words.
        </Text>

        <View style={styles.deckList}>
          {visibleEntries.map((entry) => (
            <KanjiPicker
              key={entry.kanji}
              entry={entry}
              expanded={expanded.has(entry.kanji)}
              onToggleExpanded={() => toggleExpanded(entry.kanji)}
              selectedCount={selection.selectedCountFor(entry)}
              wholeSelected={selection.isKanjiSelected(entry.kanji)}
              isVocabSelected={selection.isVocabSelected}
              onToggleKanji={() => selection.toggleKanji(entry)}
              onToggleVocab={(item) => selection.toggleVocab(entry, item)}
            />
          ))}
          {visibleEntries.length === 0 ? (
            <Banner>Nothing matches “{query}”.</Banner>
          ) : null}
        </View>
      </View>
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
