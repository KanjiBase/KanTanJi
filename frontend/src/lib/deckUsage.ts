import type { DeckUsage } from '../api/decks';
import type { I18nValue } from '../i18n';

/** What uses any of these decks, each thing once. */
export function togetherUsed(usages: readonly DeckUsage[]): DeckUsage {
  const names = (of: (usage: DeckUsage) => string[]) => [...new Set(usages.flatMap(of))];
  const sum = (of: (usage: DeckUsage) => number) => usages.reduce((total, usage) => total + of(usage), 0);
  return {
    classes: names((usage) => usage.classes),
    custom_decks: names((usage) => usage.custom_decks),
    custom_decks_deleted: names((usage) => usage.custom_decks_deleted),
    others_custom_decks: sum((usage) => usage.others_custom_decks),
    others_custom_decks_deleted: sum((usage) => usage.others_custom_decks_deleted),
    homework: names((usage) => usage.homework),
    answers: sum((usage) => usage.answers),
  };
}

/**
 * What stops working without the decks, in the order it matters. Decks built
 * from merged ones go on, as do the statistics, so merging says less.
 */
export function usageLines(usage: DeckUsage, t: I18nValue['t'], merging = false): string[] {
  const list = (items: string[]) =>
    items.length > 3 ? `${items.slice(0, 3).join(', ')} ${t('deckEditor.andMore', { count: items.length - 3 })}` : items.join(', ');
  const lines: string[] = [];
  if (usage.classes.length) lines.push(t('deckEditor.loseClasses', { classes: list(usage.classes) }));
  if (!merging) {
    if (usage.custom_decks_deleted.length) lines.push(t('deckEditor.loseCustomDeleted', { decks: list(usage.custom_decks_deleted) }));
    if (usage.custom_decks.length) lines.push(t('deckEditor.loseCustom', { decks: list(usage.custom_decks) }));
    if (usage.others_custom_decks_deleted) lines.push(t('deckEditor.loseOthersDeleted', { count: usage.others_custom_decks_deleted }));
    if (usage.others_custom_decks) lines.push(t('deckEditor.loseOthers', { count: usage.others_custom_decks }));
  }
  if (usage.homework.length) lines.push(t('deckEditor.loseHomework', { homework: list(usage.homework) }));
  if (!merging) {
    lines.push(t('deckEditor.loseDevices'));
    if (usage.answers) lines.push(t('deckEditor.loseStats', { count: usage.answers }));
  }
  return lines.map((line) => `• ${line}`);
}
