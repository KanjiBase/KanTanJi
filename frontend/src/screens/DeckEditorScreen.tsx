import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import {
  deleteDeck,
  fetchDeckUsage,
  listDecks,
  openDeckEditor,
  saveDeckContent,
  type DeckEditorDocument,
  type DeckUsage,
} from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import LinkWordDialog, { type LinkableWord } from '../components/LinkWordDialog';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import ImportEditor from '../components/ImportEditor';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import { Tag } from '../components/TaskCard';
import TextField from '../components/TextField';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import {
  deckDraftFrom,
  draftTotals,
  draftsToChoices,
  draftsToDocument,
  lessonsToInput,
  type DeckDraft,
  type DraftWord,
} from '../lib/importDraft';
import { surfaceOfTango } from '../lib/words';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import type { DeckMeta } from '../types';

type Props = {
  /** The deck to edit; without one, the page asks which. */
  deckId?: string;
};

/**
 * The deck editor: one of your own imported decks, every kanji and word
 * editable in place — the import page's review, on a deck that already exists.
 *
 * Readings and meanings (in one language or two), words and their tags, kanji
 * and words without kanji added or removed, the deck's lessons, and
 * KanjiBase's data alongside, to follow or copy from.
 * Saving updates the deck in place: words keep their ids, so a custom deck
 * built on this one, homework set on it and practice waiting on a device to
 * sync all stay valid.
 *
 * Its list holds all your own decks: a deck you built from others opens in
 * the deck builder, which edits it. Any of them can be deleted from here,
 * after a confirmation that says what will stop working. Courses come from
 * KanjiBase and are edited there.
 */
export default function DeckEditorScreen({ deckId }: Props) {
  return deckId ? <Editor deckId={deckId} /> : <Chooser />;
}

/** Step 1: which deck — or a new one, or one to delete. */
function Chooser() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  //-- The deck about to be deleted, and what uses it (null while being asked).
  const [deleting, setDeleting] = useState<{ deck: DeckMeta; usage: DeckUsage | null } | null>(null);
  const [busy, setBusy] = useState(false);
  //-- Narrowing the list, as on the Practise page: a title search and the kind.
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState<'all' | 'personal' | 'custom'>('all');

  const loadDecks = useCallback(
    (signal?: AbortSignal) =>
      listDecks(signal)
        // Your own decks: imported ones are edited here, built ones in the builder.
        .then((list) => setDecks(list.filter((deck) => deck.is_owner && (deck.kind === 'personal' || deck.kind === 'custom'))))
        .catch((err) => {
          if (signal?.aborted) return;
          setError(err instanceof ApiError ? err.message : t('common.unknownError'));
        }),
    [t],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadDecks(controller.signal);
    return () => controller.abort();
  }, [loadDecks]);

  const counts = {
    all: decks?.length ?? 0,
    personal: (decks ?? []).filter((deck) => deck.kind === 'personal').length,
    custom: (decks ?? []).filter((deck) => deck.kind === 'custom').length,
  };
  // With only one kind there is nothing to choose between.
  const shownKind = counts.personal && counts.custom ? kind : 'all';
  const needle = query.trim().toLocaleLowerCase();
  const shownDecks = (decks ?? []).filter(
    (deck) =>
      (shownKind === 'all' || deck.kind === shownKind) &&
      (!needle || deck.title.toLocaleLowerCase().includes(needle)),
  );

  const open = (deck: DeckMeta) =>
    deck.kind === 'custom' ? navigate('builder', { editDeckId: deck.id }) : navigate('deckEditor', { deckId: deck.id });

  /** Ask what uses the deck first, so the confirmation can say what stops working. */
  const askDelete = async (deck: DeckMeta) => {
    setError(null);
    setNotice(null);
    setDeleting({ deck, usage: null });
    try {
      const usage = await fetchDeckUsage(deck.id);
      setDeleting((current) => (current?.deck.id === deck.id ? { deck, usage } : current));
    } catch (err) {
      setDeleting(null);
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    const { deck } = deleting;
    setBusy(true);
    try {
      await deleteDeck(deck.id);
      setNotice(t('decks.deleted', { title: deck.title }));
      // Asked again rather than filtered: decks built from this one alone went with it.
      await loadDecks();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  return (
    <Screen>
      <PageHeader
        title={t('deckEditor.title')}
        subtitle={t('deckEditor.subtitle')}
        action={<Button label={t('deckEditor.newDeck')} onPress={() => navigate('builder')} />}
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {decks === null && !error ? <ActivityIndicator color={palette.primary} /> : null}
      {decks && decks.length === 0 ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.muted, { color: palette.textMuted }]}>{t('deckEditor.none')}</Text>
            <View style={styles.row}>
              <Button label={t('deckEditor.importOne')} onPress={() => navigate('import')} />
            </View>
          </View>
        </Card>
      ) : null}
      {decks && decks.length > 0 ? (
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
          {counts.personal && counts.custom ? (
            <OptionRow<'all' | 'personal' | 'custom'>
              size="sm"
              selected={shownKind}
              onSelect={setKind}
              choices={[
                { value: 'all', label: `${t('deckEditor.kindAll')} · ${counts.all}` },
                { value: 'personal', label: `${t('deckEditor.kindImported')} · ${counts.personal}` },
                { value: 'custom', label: `${t('deckEditor.kindBuilt')} · ${counts.custom}` },
              ]}
            />
          ) : null}
        </View>
      ) : null}
      {decks && decks.length > 0 && shownDecks.length === 0 ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('deckEditor.noMatch')}</Text>
      ) : null}
      {shownDecks.map((deck) => (
        <Card key={deck.id}>
          <View style={styles.deckRow}>
            <View style={styles.grow}>
              <Text style={[styles.deckTitle, { color: palette.text }]}>{deck.title}</Text>
              <View style={styles.meta}>
                <Tag label={deck.kind === 'custom' ? t('deckEditor.kindBuilt') : t('deckEditor.kindImported')} />
                <Text style={[styles.muted, { color: palette.textMuted }]}>
                  {t('deckEditor.counts', { kanji: deck.kanji_count, words: deck.vocab_count })}
                </Text>
              </View>
            </View>
            <View style={styles.actions}>
              <Button size="sm" variant="secondary" label={t('common.edit')} onPress={() => open(deck)} />
              <Button size="sm" variant="danger" label={t('common.delete')} onPress={() => void askDelete(deck)} />
            </View>
          </View>
        </Card>
      ))}

      <ConfirmDialog
        visible={deleting !== null}
        title={t('decks.deleteTitle')}
        message={deleting ? deleteMessage(deleting.deck, deleting.usage, t) : undefined}
        confirmLabel={busy ? t('deckEditor.deleting') : t('common.delete')}
        destructive
        onConfirm={() => {
          if (deleting?.usage && !busy) void confirmDelete();
        }}
        onCancel={() => setDeleting(null)}
      />
    </Screen>
  );
}

/**
 * What deleting a deck breaks, in the order it matters: who loses it, what
 * is built on it, homework, the devices it was downloaded to, the statistics.
 */
function deleteMessage(deck: DeckMeta, usage: DeckUsage | null, t: ReturnType<typeof useI18n>['t']): string {
  if (!usage) return t('deckEditor.checkingUse');
  const lines = [t('decks.deleteConfirm', { title: deck.title })];
  const list = (items: string[]) =>
    items.length > 3 ? `${items.slice(0, 3).join(', ')} ${t('deckEditor.andMore', { count: items.length - 3 })}` : items.join(', ');
  if (usage.classes.length) lines.push(`• ${t('deckEditor.loseClasses', { classes: list(usage.classes) })}`);
  if (usage.custom_decks_deleted.length) {
    lines.push(`• ${t('deckEditor.loseCustomDeleted', { decks: list(usage.custom_decks_deleted) })}`);
  }
  if (usage.custom_decks.length) lines.push(`• ${t('deckEditor.loseCustom', { decks: list(usage.custom_decks) })}`);
  if (usage.others_custom_decks_deleted) {
    lines.push(`• ${t('deckEditor.loseOthersDeleted', { count: usage.others_custom_decks_deleted })}`);
  }
  if (usage.others_custom_decks) lines.push(`• ${t('deckEditor.loseOthers', { count: usage.others_custom_decks })}`);
  if (usage.homework.length) lines.push(`• ${t('deckEditor.loseHomework', { homework: list(usage.homework) })}`);
  lines.push(`• ${t('deckEditor.loseDevices')}`);
  if (usage.answers) lines.push(`• ${t('deckEditor.loseStats', { count: usage.answers })}`);
  return lines.join('\n');
}

/** Step 2: the deck, in the review-and-edit view. */
function Editor({ deckId }: { deckId: string }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate, confirmLeave } = useNavigation();
  const [opened, setOpened] = useState<DeckEditorDocument | null>(null);
  const [value, setValue] = useState<DeckDraft>({ drafts: [], lessons: [], found: [] });
  const [saved, setSaved] = useState('');
  const [title, setTitle] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [linking, setLinking] = useState<LinkableWord | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const document = await openDeckEditor(deckId, signal);
        if (signal?.aborted) return;
        const fresh = deckDraftFrom(document.document, document.matches, document.lessons, document.language);
        setOpened(document);
        setValue(fresh);
        setTitle(document.deck.title);
        // What "unchanged" looks like, ids aside, to know when there is something to save.
        setSaved(fingerprint(fresh, document.deck.title));
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [deckId, t],
  );

  useEffect(() => {
    const controller = new AbortController();
    setOpened(null);
    setError(null);
    setNotice(null);
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const totals = useMemo(() => draftTotals(value.drafts), [value.drafts]);
  const dirty = opened !== null && fingerprint(value, title) !== saved;
  useUnsavedChanges(dirty && !saving);

  // Linking changes the saved word, and the page then reads the deck again.
  const link = (word: DraftWord) => {
    if (!word.serverId) return;
    if (dirty) {
      setNotice(null);
      setError(t('linkWord.saveFirst'));
      return;
    }
    setError(null);
    setLinking({ id: word.serverId, surface: surfaceOfTango(word.tango), detail: `${word.tango} · ${word.imi}` });
  };

  const save = async () => {
    if (!opened) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const result = await saveDeckContent(deckId, {
        title: title.trim() || opened.deck.title,
        entries: draftsToDocument(value.drafts, opened.language),
        kanjibase: draftsToChoices(value.drafts, [...opened.matches, ...value.found]),
        lessons: lessonsToInput(value.lessons),
        openedWords: opened.document.flatMap((entry) => entry.vocab.flatMap((word) => word.id ?? [])),
      });
      setNotice(
        t('deckEditor.saved', {
          added: result.added,
          updated: result.updated,
          removed: result.removed,
          kanji: result.kanji ?? 0,
        }),
      );
      // Reopened, so new words have their ids and KanjiBase's matches are current.
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Screen>
      <PageHeader
        title={opened ? t('deckEditor.editing', { title: opened.deck.title }) : t('deckEditor.title')}
        subtitle={t('deckEditor.editingSubtitle')}
        action={
          <Button variant="secondary" label={t('deckEditor.another')} onPress={() => navigate('deckEditor')} />
        }
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {!opened && !error ? <ActivityIndicator color={palette.primary} /> : null}
      {linking ? (
        <LinkWordDialog
          word={linking}
          onClose={() => setLinking(null)}
          onLinked={() => {
            setLinking(null);
            void load();
          }}
        />
      ) : null}

      {opened ? (
        <>
          <Card>
            <View style={styles.block}>
              <TextField label={t('import.deckName')} value={title} onChangeText={setTitle} />
            </View>
          </Card>

          <Card>
            <View style={styles.block}>
              <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('import.edit.title')}</Text>
              <ImportEditor
                value={value}
                matches={opened.matches}
                language={opened.language}
                onChange={setValue}
                purpose="edit"
                onLinkWord={link}
              />
            </View>
          </Card>

          <Card>
            <View style={styles.block}>
              <Text style={[styles.muted, { color: totals.words ? palette.textMuted : palette.danger }]}>
                {totals.words
                  ? t('deckEditor.willHave', { kanji: totals.kanji, words: totals.words })
                  : t('deckEditor.nothingLeft')}
              </Text>
              <View style={styles.row}>
                <Button
                  label={saving ? t('deckEditor.saving') : t('deckEditor.save')}
                  loading={saving}
                  disabled={!dirty || totals.words === 0}
                  onPress={save}
                  fullWidth={!isWide}
                />
                <Button
                  variant="secondary"
                  label={t('deckEditor.discard')}
                  disabled={!dirty || saving}
                  onPress={() =>
                    confirmLeave(() => {
                      setNotice(null);
                      void load();
                    })
                  }
                />
              </View>
              {!dirty ? (
                <Text style={[styles.muted, { color: palette.textMuted }]}>{t('deckEditor.noChanges')}</Text>
              ) : null}
            </View>
          </Card>
        </>
      ) : null}
    </Screen>
  );
}

/** The drafts, lessons and title as they would be saved, without the page's own keys. */
function fingerprint(value: DeckDraft, title: string): string {
  return JSON.stringify([
    title.trim(),
    value.lessons,
    value.drafts.map((draft) => ({
      ...draft,
      id: undefined,
      words: draft.words.map((word) => ({ ...word, id: undefined })),
    })),
  ]);
}

const styles = StyleSheet.create({
  block: { gap: spacing.lg },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  deckRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  meta: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  actions: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  toolbar: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  search: { flexGrow: 1, flexBasis: 240 },
  searchInput: { paddingVertical: spacing.sm },
  grow: { flex: 1, minWidth: 180, gap: 4 },
  deckTitle: { fontSize: 17, fontWeight: '700' },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  muted: { fontSize: 14, lineHeight: 21 },
});
