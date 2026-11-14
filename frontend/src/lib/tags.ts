import type { I18nValue, TranslationKey } from '../i18n';
import type { DeckDetail } from '../types';

/**
 * Word tags.
 *
 * A tag is any short text on a word. KanjiBase's word labels arrive as tags
 * (``godan``, ``meishi``…) and get readable names here; anything else — a
 * deck's own tags, typed in the editor or brought by a file — is shown as it
 * is written.
 */
const KANJIBASE: Record<string, TranslationKey> = {
  ichidan: 'tags.ichidan',
  godan: 'tags.godan',
  tadoushi: 'tags.tadoushi',
  jidoushi: 'tags.jidoushi',
  suru: 'tags.suru',
  i: 'tags.i',
  na: 'tags.na',
  fukisokuna: 'tags.fukisokuna',
  meishi: 'tags.meishi',
};

/** KanjiBase's labels, in its order: offered as suggestions in the editors. */
export const KANJIBASE_TAGS = Object.keys(KANJIBASE);

/** A tag as it is shown: KanjiBase's labels by name, anything else as written. */
export function tagName(tag: string, t: I18nValue['t']): string {
  const key = KANJIBASE[tag];
  return key ? t(key) : tag;
}

export type TagCount = { tag: string; count: number };

/** Every tag in a deck, with how many words carry it; KanjiBase's first, then A–Z. */
export function deckTags(deck: Pick<DeckDetail, 'entries'>): TagCount[] {
  const counts = new Map<string, number>();
  for (const entry of deck.entries) {
    for (const item of entry.vocab) {
      for (const tag of item.labels ?? []) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
  }
  return sortTags([...counts].map(([tag, count]) => ({ tag, count })));
}

/** KanjiBase's labels first in their own order, then the rest alphabetically. */
export function sortTags<T extends { tag: string }>(tags: T[]): T[] {
  const order = (tag: string) => {
    const index = KANJIBASE_TAGS.indexOf(tag);
    return index === -1 ? KANJIBASE_TAGS.length : index;
  };
  return [...tags].sort((a, b) => order(a.tag) - order(b.tag) || a.tag.localeCompare(b.tag));
}

/** A typed tag, cleaned the way the server cleans it: trimmed, inner space single. */
export function cleanTag(value: string): string {
  return value.split(/\s+/).filter(Boolean).join(' ').slice(0, 40);
}
