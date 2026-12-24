import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { pairWord } from '../api/words';
import { useSync } from '../context/SyncContext';
import { usePreference } from '../hooks/usePreference';
import { useWordLookup, type WordLookupState } from '../hooks/useWordLookup';
import { useI18n } from '../i18n';
import type { FoundWord } from '../lib/words';
import { spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import KanjiBaseWords from './KanjiBaseWords';

export type LinkableWord = {
  id: string;
  surface: string;
  /** As the learner has it: reading and meaning. */
  detail: string;
};

type Props = {
  word: LinkableWord;
  /** The KanjiBase word it was accepted as; without it, KanjiBase is searched. */
  theirs?: FoundWord | null;
  onClose: () => void;
  onLinked: () => void;
};

/** Links a word of an own deck to KanjiBase's, taking its text or keeping one's own. */
export default function LinkWordDialog({ word, theirs = null, onClose, onLinked }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { autoAllowed, syncNow } = useSync();
  const [remembered, remember] = usePreference('words');
  const searched = useWordLookup(theirs ? '' : word.surface);
  const lookup: WordLookupState = theirs
    ? { status: 'done', words: [{ ...theirs, exact: true }], readings: [] }
    : searched;
  const [picked, setPicked] = useState<FoundWord | null | undefined>(undefined);
  const [ownChoice, setOwnChoice] = useState<'replace' | 'keep' | null>(null);
  const [linking, setLinking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const match = picked === undefined ? lookup.words.find((one) => one.exact) ?? null : picked;
  const choice = ownChoice ?? remembered?.kb_choice ?? 'replace';

  const link = async () => {
    if (!match) return;
    setLinking(true);
    setError(null);
    try {
      await pairWord(word.id, match.kb_entity_id, choice);
      remember({ deck_id: remembered?.deck_id ?? null, kb_choice: choice });
      // The copy of the deck on this device has to change with it.
      if (autoAllowed) void syncNow();
      onLinked();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      setLinking(false);
    }
  };

  return (
    <Dialog
      visible
      title={t('linkWord.title', { word: word.surface })}
      onClose={onClose}
      footer={
        <>
          <Button label={t('common.cancel')} variant="secondary" onPress={onClose} />
          <Button label={t('linkWord.link')} disabled={!match} loading={linking} onPress={() => void link()} />
        </>
      }
    >
      <View style={styles.body}>
        {error ? <Banner tone="error">{error}</Banner> : null}
        <Text style={[styles.mine, { color: palette.text }]}>{t('linkWord.yours', { word: word.detail })}</Text>
        <KanjiBaseWords lookup={lookup} match={match} onPick={setPicked} choice={choice} onChoose={setOwnChoice} />
      </View>
    </Dialog>
  );
}

const styles = StyleSheet.create({
  body: { gap: spacing.md },
  mine: { fontSize: 15, lineHeight: 22 },
});
