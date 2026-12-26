import React, { useState } from 'react';

import { ApiError } from '../api/client';
import { deleteDeck } from '../api/decks';
import { useDeckUsage } from '../hooks/useDeckUsage';
import { useI18n } from '../i18n';
import { usageLines } from '../lib/deckUsage';
import type { DeckMeta } from '../types';
import ConfirmDialog from './ConfirmDialog';

type Props = {
  /** The decks about to be deleted; none closes the dialog. */
  decks: DeckMeta[];
  onClose: () => void;
  onDeleted: (decks: DeckMeta[]) => void;
  onError: (message: string) => void;
};

/** Asks before decks are deleted, saying what will stop working: that is asked of the server first. */
export default function DeleteDeckDialog({ decks, onClose, onDeleted, onError }: Props) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const fail = (err: unknown) => {
    onError(err instanceof ApiError ? err.message : t('common.unknownError'));
    onClose();
  };
  const usage = useDeckUsage(decks.map((deck) => deck.id), fail);

  const confirm = async () => {
    if (!usage || busy) return;
    setBusy(true);
    const gone: DeckMeta[] = [];
    try {
      for (const deck of decks) {
        await deleteDeck(deck.id);
        gone.push(deck);
      }
      onClose();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
      if (gone.length) onDeleted(gone);
    }
  };

  const titles = decks.map((deck) => deck.title).join(', ');
  return (
    <ConfirmDialog
      visible={decks.length > 0}
      title={decks.length > 1 ? t('decks.deleteManyTitle', { count: decks.length }) : t('decks.deleteTitle')}
      message={usage ? [t('decks.deleteConfirm', { title: titles }), ...usageLines(usage, t)].join('\n') : t('deckEditor.checkingUse')}
      confirmLabel={busy ? t('deckEditor.deleting') : t('common.delete')}
      destructive
      onConfirm={() => void confirm()}
      onCancel={onClose}
    />
  );
}
