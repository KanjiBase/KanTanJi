import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { openDeckEditor, saveDeckContent, type DeckEditorDocument } from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import LinkWordDialog, { type LinkableWord } from '../components/LinkWordDialog';
import Card from '../components/Card';
import ImportEditor from '../components/ImportEditor';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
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
import MyDecksScreen from './MyDecksScreen';

type Props = {
  /** The deck to edit; without one (the page reloaded), the list to pick it from. */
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
 * A deck built from others is edited in the deck builder, and courses in
 * KanjiBase, where they come from.
 */
export default function DeckEditorScreen({ deckId }: Props) {
  return deckId ? <Editor deckId={deckId} /> : <MyDecksScreen />;
}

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
          <Button variant="secondary" label={t('myDecks.all')} onPress={() => navigate('myDecks')} />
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
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  muted: { fontSize: 14, lineHeight: 21 },
});
