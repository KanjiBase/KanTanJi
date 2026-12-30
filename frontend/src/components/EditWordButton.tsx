import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { listDecks } from '../api/decks';
import { editWord } from '../api/words';
import { ApiError } from '../api/client';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { parseTango } from '../lib/furigana';
import { kanjibaseWordUrl } from '../lib/kanjibase';
import { meaningOf } from '../lib/meaning';
import { spacing, useTheme } from '../theme';
import type { VocabItem } from '../types';
import Button from './Button';
import Dialog from './Dialog';
import KanjiBaseLink from './KanjiBaseLink';
import Ruby from './Ruby';
import TextField from './TextField';

type Word = Pick<VocabItem, 'id' | 'deck_id' | 'surface' | 'tango_raw' | 'imi' | 'meanings' | 'kb_entity_id' | 'library' | 'furigana_auto'>;

/** The ids of the decks whose words the learner may correct here: imported decks of their own. */
function useOwnDecks(): ReadonlySet<string> | null {
  const [own, setOwn] = useState<ReadonlySet<string> | null>(null);
  const { version } = useSync();
  useEffect(() => {
    let cancelled = false;
    listDecks()
      .then((decks) => {
        if (!cancelled) setOwn(new Set(decks.filter((deck) => deck.kind === 'personal' && deck.is_owner).map((deck) => deck.id)));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [version]);
  return own;
}

/**
 * The pencil on a word: a word of KanjiBase is corrected there, by a proposal
 * (one source of content); a word of the learner's own deck here. Nothing for
 * a word of a class's or someone else's deck.
 */
export default function EditWordButton({ word }: { word: Word }) {
  const { t } = useI18n();
  const own = useOwnDecks();
  const [editing, setEditing] = useState(false);
  if (word.kb_entity_id) {
    return <KanjiBaseLink url={kanjibaseWordUrl(word.kb_entity_id)} label={t('kanjibase.open', { name: word.surface })} />;
  }
  if (!own?.has(word.deck_id)) return null;
  return (
    <>
      <KanjiBaseLink onPress={() => setEditing(true)} label={t('editWord.title', { name: word.surface })} />
      {editing ? <EditWordDialog word={word} onClose={() => setEditing(false)} /> : null}
    </>
  );
}

/**
 * A word whose furigana was guessed when its deck came in (each kanji's part
 * of a reading given whole): it says so lightly, and one tap keeps it as it is.
 * Correcting it is the pencil's.
 */
export function GuessedFurigana({ word }: { word: Word }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { syncNow } = useSync();
  const own = useOwnDecks();
  const [kept, setKept] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!word.furigana_auto || kept || !own?.has(word.deck_id)) return null;
  const language = meaningLanguage ?? 'en';
  const keep = async () => {
    setSaving(true);
    setError(null);
    try {
      await editWord(word.id, { tango: word.tango_raw, meaning: meaningOf(word, language), language });
      setKept(true);
      void syncNow();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSaving(false);
    }
  };
  return (
    <View style={styles.guessed}>
      <Text style={[styles.hint, styles.guessedText, { color: palette.textMuted }]}>{t('editWord.guessed')}</Text>
      <Button size="sm" variant="ghost" label={t('editWord.looksRight')} loading={saving} online onPress={() => void keep()} />
      {error ? <Text style={[styles.hint, { color: palette.danger }]}>{error}</Text> : null}
    </View>
  );
}

function EditWordDialog({ word, onClose }: { word: Word; onClose: () => void }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isOnline } = useNetwork();
  const { syncNow } = useSync();
  const language = meaningLanguage ?? 'en';
  const [tango, setTango] = useState(word.tango_raw);
  const [meaning, setMeaning] = useState(meaningOf(word, language));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await editWord(word.id, { tango, meaning, language });
      void syncNow();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      visible
      title={t('editWord.title', { name: word.surface })}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button label={t('common.save')} loading={saving} disabled={!isOnline || !tango.trim() || !meaning.trim()} onPress={save} />
        </>
      }
    >
      <View style={styles.preview}>
        <Ruby segments={parseTango(tango)} size={36} reserveEmpty={false} asWritten showRuby />
      </View>
      <TextField label={t('editWord.tango')} value={tango} onChangeText={setTango} autoCapitalize="none" autoCorrect={false} />
      <Text style={[styles.hint, { color: palette.textMuted }]}>{t('editWord.tangoHint')}</Text>
      <TextField label={t('editWord.meaning')} value={meaning} onChangeText={setMeaning} />
      {error ? <Text style={[styles.hint, { color: palette.danger }]}>{error}</Text> : null}
    </Dialog>
  );
}

const styles = StyleSheet.create({
  preview: { alignItems: 'center', paddingVertical: spacing.sm },
  hint: { fontSize: 13, lineHeight: 18 },
  guessed: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'center', gap: spacing.xs },
  guessedText: { flexShrink: 1 },
});
