import React, { useEffect, useState } from 'react';

import { ApiError } from '../api/client';
import { deleteDeck, fetchDeckUsage, type DeckUsage } from '../api/decks';
import { useI18n } from '../i18n';
import type { DeckMeta } from '../types';
import ConfirmDialog from './ConfirmDialog';

type Props = {
  /** The deck about to be deleted; `null` closes the dialog. */
  deck: DeckMeta | null;
  onClose: () => void;
  onDeleted: (deck: DeckMeta) => void;
  onError: (message: string) => void;
};

/** Asks before a deck is deleted, saying what will stop working: that is asked of the server first. */
export default function DeleteDeckDialog({ deck, onClose, onDeleted, onError }: Props) {
  const { t } = useI18n();
  const [known, setKnown] = useState<{ deckId: string; usage: DeckUsage } | null>(null);
  const [busy, setBusy] = useState(false);
  const usage = known && known.deckId === deck?.id ? known.usage : null;

  const fail = (err: unknown) => {
    onError(err instanceof ApiError ? err.message : t('common.unknownError'));
    onClose();
  };

  useEffect(() => {
    if (!deck) return;
    let cancelled = false;
    fetchDeckUsage(deck.id)
      .then((answer) => !cancelled && setKnown({ deckId: deck.id, usage: answer }))
      .catch((err) => !cancelled && fail(err));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deck?.id]);

  const confirm = async () => {
    if (!deck || !usage || busy) return;
    setBusy(true);
    try {
      await deleteDeck(deck.id);
      onDeleted(deck);
      onClose();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ConfirmDialog
      visible={deck !== null}
      title={t('decks.deleteTitle')}
      message={deck ? deleteMessage(deck, usage, t) : undefined}
      confirmLabel={busy ? t('deckEditor.deleting') : t('common.delete')}
      destructive
      onConfirm={() => void confirm()}
      onCancel={onClose}
    />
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
