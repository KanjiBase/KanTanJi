import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { ApiError } from '../api/client';
import { openDeckEditor, saveDeckContent, type DeckEditorDocument } from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import LinkWordDialog from '../components/LinkWordDialog';
import DraftEditor from '../components/DraftEditor';
import MoveWordsDialog from '../components/MoveWordsDialog';
import PageBar from '../components/PageBar';
import PageHeader from '../components/PageHeader';
import RowActions from '../components/RowActions';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useSync } from '../context/SyncContext';
import { useMyDecks } from '../hooks/useMyDecks';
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
 * One of your own imported decks, a word or a kanji to a row, all of it to
 * change. Saving updates the deck in place: words keep their ids, so a custom
 * deck built on this one, homework set on it and practice waiting on a device
 * to sync all stay valid.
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
  const { autoAllowed, syncNow } = useSync();
  const { schedule } = useMyDecks();
  const { navigate, confirmLeave } = useNavigation();
  const [opened, setOpened] = useState<DeckEditorDocument | null>(null);
  const [value, setValue] = useState<DeckDraft>({ drafts: [], lessons: [], found: [] });
  const [saved, setSaved] = useState('');
  const [title, setTitle] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [linking, setLinking] = useState<DraftWord[]>([]);
  const [moving, setMoving] = useState<DraftWord[] | null>(null);
  // Read again, the rows are others: nothing picked or open before means anything.
  const [generation, setGeneration] = useState(0);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const document = await openDeckEditor(deckId, signal);
        if (signal?.aborted) return;
        const fresh = deckDraftFrom(document.document, document.matches, document.lessons, document.language);
        setOpened(document);
        setValue(fresh);
        setTitle(document.deck.title);
        setGeneration((now) => now + 1);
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

  // These change the saved deck, and the page then reads it again.
  const whenSaved = (act: () => void) => {
    setNotice(null);
    setError(dirty ? t('deckEditor.saveFirst') : null);
    if (!dirty) act();
  };

  const linkedAny = useRef(false);
  const linkNext = (words: DraftWord[]) => {
    setLinking(words);
    if (words.length || !linkedAny.current) return;
    linkedAny.current = false;
    void load();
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
      if (autoAllowed) void syncNow();
      // Reopened, so new words have their ids and KanjiBase's matches are current.
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSaving(false);
    }
  };

  const header = (
    <>
      <PageHeader
        title={opened ? opened.deck.title : t('deckEditor.title')}
        subtitle={t('deckEditor.editingSubtitle')}
        action={<Button variant="secondary" label={t('myDecks.all')} onPress={() => navigate('myDecks')} />}
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
    </>
  );
  if (!opened) {
    return (
      <Screen>
        {header}
        {error ? null : <ActivityIndicator color={palette.primary} />}
      </Screen>
    );
  }

  return (
    <>
      <DraftEditor
        key={generation}
        value={value}
        matches={opened.matches}
        language={opened.language}
        onChange={setValue}
        purpose="edit"
        schedule={schedule}
        onLinkWords={(words) => whenSaved(() => setLinking(words))}
        actions={(words, rows, done) => (
          <>
            <RowActions rows={rows} onDone={done} />
            <Button size="sm" variant="secondary" label={t('move.open')} onPress={() => whenSaved(() => setMoving(words))} />
          </>
        )}
        header={
          <>
            {header}
            <View style={styles.name}>
              <TextField label={t('import.deckName')} value={title} onChangeText={setTitle} />
            </View>
          </>
        }
        footer={
          dirty ? (
            <PageBar
              label={
                totals.words
                  ? t('deckEditor.willHave', { kanji: totals.kanji, words: totals.words })
                  : t('deckEditor.nothingLeft')
              }
              warn={totals.words === 0}
            >
              <Button
                size="sm"
                variant="secondary"
                label={t('deckEditor.discard')}
                disabled={saving}
                onPress={() =>
                  confirmLeave(() => {
                    setNotice(null);
                    void load();
                  })
                }
              />
              <Button
                size="sm"
                label={saving ? t('deckEditor.saving') : t('deckEditor.save')}
                loading={saving}
                disabled={totals.words === 0}
                onPress={() => void save()}
              />
            </PageBar>
          ) : null
        }
      />
      {linking.length ? (
        <LinkWordDialog
          key={linking[0].id}
          word={{ id: linking[0].serverId!, surface: surfaceOfTango(linking[0].tango), detail: `${linking[0].tango} · ${linking[0].imi}` }}
          left={linking.length - 1}
          onSkip={linking.length > 1 ? () => linkNext(linking.slice(1)) : undefined}
          onClose={() => linkNext([])}
          onLinked={() => {
            linkedAny.current = true;
            linkNext(linking.slice(1));
          }}
        />
      ) : null}
      {moving ? (
        <MoveWordsDialog
          deckId={deckId}
          wordIds={moving.flatMap((word) => word.serverId ?? [])}
          onClose={() => setMoving(null)}
          onMoved={({ moved, joined }, copied) => {
            setMoving(null);
            setNotice([t(copied ? 'move.copied' : 'move.moved', { count: moved }), ...(joined ? [t('move.joined', { count: joined })] : [])].join(' '));
            if (autoAllowed) void syncNow();
            void load();
          }}
        />
      ) : null}
    </>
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

const styles = StyleSheet.create({ name: { maxWidth: 480, gap: spacing.sm } });
