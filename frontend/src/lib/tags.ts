import type { I18nValue, TranslationKey } from '../i18n';
import type { DeckDetail, VocabItem } from '../types';

/**
 * Word tags.
 *
 * A tag is any short text on a word. From KanjiBase come its grammar labels
 * (``godan``, ``meishi``…) and its tags: the managed ones filled from lists
 * (``genki:L03``, ``jlpt:N5``, ``wk:12``) and free ones typed in its editor.
 * A deck may add its own. Names are given by rule, so a tag KanjiBase adds
 * later shows up here without a change: the grammar labels by their names,
 * the managed tags as "Genki lesson 3" / "JLPT N5" / "WaniKani level 12" (as
 * KanjiBase's own pages do), anything else as it is written.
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

/** KanjiBase's grammar labels, in its order: offered as suggestions in the editors. */
export const KANJIBASE_TAGS = Object.keys(KANJIBASE);

/** Own keys only: a free tag named `toString` is not a grammar label. */
const grammarKey = (tag: string): TranslationKey | undefined =>
  Object.prototype.hasOwnProperty.call(KANJIBASE, tag) ? KANJIBASE[tag] : undefined;

/**
 * The groups tags fall into, in the order they are shown. Choosing tags in
 * practice takes any tag within a group and all groups at once (`matchesTags`).
 */
export const TAG_GROUPS = ['type', 'genki', 'jlpt', 'wk', 'other'] as const;
export type TagGroup = (typeof TAG_GROUPS)[number];

const SOURCE_NAMESPACES = ['genki', 'jlpt', 'wk'] as const;

/**
 * The group a tag counts in: a KanjiBase list by its prefix, `type` for the
 * grammar labels, `other` for the rest. Mirrors `tag_group` in
 * `backend/app/services/tag_groups.py`.
 */
export function tagGroup(tag: string): TagGroup {
  const colon = tag.indexOf(':');
  if (colon > 0) {
    const namespace = tag.slice(0, colon);
    if ((SOURCE_NAMESPACES as readonly string[]).includes(namespace)) return namespace as TagGroup;
  }
  return grammarKey(tag) ? 'type' : 'other';
}

/**
 * Whether a word with these tags is in, given the chosen ones: for every
 * group a chosen tag is in, one of that group's chosen tags. Nothing chosen
 * lets every word in. Mirrors `matches_tags` on the server; both are held to
 * `data/tag-filter-fixtures.json`.
 */
export function matchesTags(wordTags: readonly string[] | undefined, chosen: readonly string[] | null | undefined): boolean {
  if (!chosen || chosen.length === 0) return true;
  const wanted = new Map<TagGroup, Set<string>>();
  for (const tag of chosen) {
    const group = tagGroup(tag);
    const set = wanted.get(group) ?? new Set<string>();
    set.add(tag);
    wanted.set(group, set);
  }
  const have = new Set(wordTags ?? []);
  return [...wanted.values()].every((set) => [...set].some((tag) => have.has(tag)));
}

/** A tag as it is shown: by its name, or as written. */
export function tagName(tag: string, t: I18nValue['t']): string {
  const key = grammarKey(tag);
  if (key) return t(key);
  const [namespace, value = ''] = splitTag(tag);
  if (namespace === 'genki' && /^L\d+$/i.test(value)) return t('tags.genkiLesson', { n: Number(value.slice(1)) });
  if (namespace === 'jlpt' && value) return `JLPT ${value}`;
  if (namespace === 'wk' && /^\d+$/.test(value)) return t('tags.wkLevel', { n: Number(value) });
  return tag;
}

/** A tag in a few characters, for a kanji tile: N5, WK 12, G3; the rest by its name. */
export function shortTagName(tag: string, t: I18nValue['t']): string {
  const [namespace, value = ''] = splitTag(tag);
  if (namespace === 'jlpt' && value) return value;
  if (namespace === 'wk' && /^\d+$/.test(value)) return `WK ${Number(value)}`;
  if (namespace === 'genki' && /^L\d+$/i.test(value)) return `G${Number(value.slice(1))}`;
  return tagName(tag, t);
}

function splitTag(tag: string): [string, string | undefined] {
  const colon = tag.indexOf(':');
  return colon > 0 ? [tag.slice(0, colon), tag.slice(colon + 1)] : [tag, undefined];
}

export type TagCount = { tag: string; count: number };

/** How many of these words carry each tag. */
export function countTags(words: readonly Pick<VocabItem, 'labels'>[]): TagCount[] {
  const counts = new Map<string, number>();
  for (const item of words) {
    for (const tag of item.labels ?? []) counts.set(tag, (counts.get(tag) ?? 0) + 1);
  }
  return sortTags([...counts].map(([tag, count]) => ({ tag, count })));
}

/** Every tag in a deck, with how many words carry it, in display order. */
export function deckTags(deck: Pick<DeckDetail, 'entries'>): TagCount[] {
  return countTags(deck.entries.flatMap((entry) => entry.vocab));
}

/**
 * Display order: by group (`TAG_GROUPS`); grammar labels in KanjiBase's
 * order; list tags by number (Genki lessons and WaniKani levels up, JLPT from
 * N5, the easiest); the rest A–Z. Mirrors KanjiBase's `tag_sort_key`.
 */
export function sortTags<T extends { tag: string }>(tags: T[]): T[] {
  const key = (tag: string): [number, number, string] => {
    const group = tagGroup(tag);
    const groupIndex = TAG_GROUPS.indexOf(group);
    if (group === 'type') return [groupIndex, KANJIBASE_TAGS.indexOf(tag), tag];
    if (group === 'other') return [groupIndex, 0, tag];
    const digits = (splitTag(tag)[1] ?? '').replace(/\D/g, '');
    const number = digits ? Number(digits) : 0;
    return [groupIndex, group === 'jlpt' ? -number : number, tag];
  };
  return [...tags].sort((a, b) => {
    const [ga, na, ta] = key(a.tag);
    const [gb, nb, tb] = key(b.tag);
    return ga - gb || na - nb || ta.localeCompare(tb);
  });
}

/** A typed tag, cleaned the way the server cleans it: trimmed, inner space single. */
export function cleanTag(value: string): string {
  return value.split(/\s+/).filter(Boolean).join(' ').slice(0, 40);
}
