import React, { useState } from 'react';
import { StyleSheet, Text } from 'react-native';

import { ApiError } from '../api/client';
import { moveWords, type MovedWords } from '../api/decks';
import { useMyDecks } from '../hooks/useMyDecks';
import { useI18n } from '../i18n';
import { sortDecks } from '../lib/deckProgress';
import { partName } from '../lib/deckRows';
import { ownDecks } from '../lib/words';
import { spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import OptionRow from './OptionRow';
import SearchSelect from './SearchSelect';
import TextField from './TextField';

const NEW = '*new';
const NO_PART = '*none';

type Props = { deckId: string; wordIds: string[]; onClose: () => void; onMoved: (done: MovedWords, copied: boolean) => void };

/** Words of an own deck into another, or into a new one: moved there, or there as well. */
export default function MoveWordsDialog({ deckId, wordIds, onClose, onMoved }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { decks, details } = useMyDecks();
  const [copy, setCopy] = useState(false);
  const [target, setTarget] = useState<string>(NEW);
  const [title, setTitle] = useState('');
  const [part, setPart] = useState(NO_PART);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const others = sortDecks((decks ?? []).filter((deck) => deck.id !== deckId && ownDecks([deck]).length > 0).map((deck) => ({ ...deck, place: null })), 'name');
  const lessons = details.get(target)?.lessons ?? [];

  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const toDeck = target === NEW ? null : target;
      const done = await moveWords(deckId, wordIds, { toDeck, newTitle: title.trim(), lesson: part === NO_PART ? null : part, copy });
      onMoved(done, copy);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      setBusy(false);
    }
  };

  return (
    <Dialog
      visible
      title={t('move.title', { count: wordIds.length })}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button label={t(copy ? 'move.copyNow' : 'move.moveNow')} loading={busy} disabled={target === NEW && !title.trim()} onPress={() => void go()} />
        </>
      }
    >
      {error ? <Banner tone="error">{error}</Banner> : null}
      <OptionRow<'move' | 'copy'>
        selected={copy ? 'copy' : 'move'}
        onSelect={(value) => setCopy(value === 'copy')}
        choices={[
          { value: 'move', label: t('move.move') },
          { value: 'copy', label: t('move.copy') },
        ]}
      />
      <Text style={[styles.hint, { color: palette.textMuted }]}>{t(copy ? 'move.copyHint' : 'move.moveHint')}</Text>
      <SearchSelect
        label={t('move.to')}
        options={[{ value: NEW, label: t('move.newDeck') }, ...others.map((deck) => ({ value: deck.id, label: deck.title }))]}
        selected={[target]}
        onChange={([value]) => {
          setTarget(value ?? NEW);
          setPart(NO_PART);
        }}
        placeholder={t('move.newDeck')}
        searchPlaceholder={t('practice.searchDecks')}
        noMatches={t('deckEditor.noMatch')}
      />
      {target === NEW ? <TextField label={t('import.deckName')} value={title} onChangeText={setTitle} maxLength={64} /> : null}
      {lessons.length ? (
        <SearchSelect
          label={t('rows.part')}
          options={[{ value: NO_PART, label: t('lessons.noLesson') }, ...lessons.map((lesson) => ({ value: lesson.key, label: partName(lessons, lesson.key) }))]}
          selected={[part]}
          onChange={([value]) => setPart(value ?? NO_PART)}
          placeholder={t('lessons.noLesson')}
          searchPlaceholder={t('rows.search')}
          noMatches={t('rows.noMatch')}
        />
      ) : null}
    </Dialog>
  );
}

const styles = StyleSheet.create({ hint: { fontSize: 14, lineHeight: 21, marginTop: -spacing.sm } });
