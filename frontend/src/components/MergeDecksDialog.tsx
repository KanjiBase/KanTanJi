import React, { useState } from 'react';
import { StyleSheet, Text } from 'react-native';

import { ApiError } from '../api/client';
import { mergeDecks, type MergeParts } from '../api/decks';
import { useDeckUsage } from '../hooks/useDeckUsage';
import { useI18n } from '../i18n';
import { usageLines } from '../lib/deckUsage';
import { useTheme } from '../theme';
import type { DeckMeta } from '../types';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import OptionRow from './OptionRow';
import TextField from './TextField';

type Props = {
  /** In the order they are listed; the first one takes in the others. */
  decks: DeckMeta[];
  onClose: () => void;
  onMerged: (into: string, title: string) => void;
};

/** Own decks into one: under which name, with what parts, and what stops working. */
export default function MergeDecksDialog({ decks, onClose, onMerged }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [title, setTitle] = useState(decks[0].title);
  const [parts, setParts] = useState<MergeParts>('decks');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fail = (err: unknown) => setError(err instanceof ApiError ? err.message : t('common.unknownError'));
  const usage = useDeckUsage(decks.slice(1).map((deck) => deck.id), fail);
  const lost = usage ? usageLines(usage, t, true) : [];
  const text = [styles.hint, { color: palette.textMuted }];

  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const { deck_id } = await mergeDecks(decks.map((deck) => deck.id), title.trim(), parts);
      onMerged(deck_id, title.trim());
    } catch (err) {
      fail(err);
      setBusy(false);
    }
  };

  return (
    <Dialog
      visible
      title={t('merge.title', { count: decks.length })}
      subtitle={decks.map((deck) => deck.title).join(' + ')}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button label={t('merge.now')} loading={busy} disabled={!title.trim() || usage === null} onPress={() => void go()} />
        </>
      }
    >
      {error ? <Banner tone="error">{error}</Banner> : null}
      <TextField label={t('merge.name')} value={title} onChangeText={setTitle} maxLength={64} />
      <OptionRow<MergeParts>
        size="sm"
        selected={parts}
        onSelect={setParts}
        choices={[
          { value: 'decks', label: t('merge.partsDecks') },
          { value: 'keep', label: t('merge.partsKeep') },
          { value: 'none', label: t('merge.partsNone') },
        ]}
      />
      <Text style={text}>{t('merge.hint')}</Text>
      {usage === null && !error ? <Text style={text}>{t('deckEditor.checkingUse')}</Text> : null}
      {lost.length ? <Banner tone="error">{lost.join('\n')}</Banner> : null}
    </Dialog>
  );
}

const styles = StyleSheet.create({ hint: { fontSize: 14, lineHeight: 21 } });
