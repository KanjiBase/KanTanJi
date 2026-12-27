import { containsKanji, isKanji } from '../offline/kana';
import type { DeckDetail, RubySegment } from '../types';
import type { Schedule } from './schedule';
import type { Source } from './today';

/**
 * How Japanese is written on screen (PRINCIPLES.md, 2): always in kanji, in
 * kanji only where the learner knows them and in kana elsewhere, or in kana
 * alone. Only what is shown changes: what is asked and graded stays the same,
 * and where a kanji is itself the question it is shown as it is written.
 */
export type Script = 'kanji' | 'learnt' | 'kana';

export const SCRIPTS: readonly Script[] = ['kanji', 'learnt', 'kana'];
export const DEFAULT_SCRIPT: Script = 'kanji';

const KANJI_ITEM = 'kanji:';

/** The deck's kanji in the order they are taught. */
function orderOf(deck: DeckDetail): string[] {
  const listed = (deck.lessons ?? []).flatMap((lesson) => lesson.kanji);
  return [...new Set([...listed, ...deck.entries.map((entry) => entry.kanji).filter(Boolean)])];
}

/** A deck's kanji up to the furthest one a source has in play; the whole deck without a part. */
function upToWhereStudied({ deck, pool, skips }: Source): string[] {
  const order = orderOf(deck);
  if (!pool?.lessonKeys?.length && !pool?.characters?.length) return order;
  const picked = new Set([...(pool.characters ?? []), ...(skips ?? [])]);
  for (const lesson of deck.lessons ?? []) {
    if (pool.lessonKeys?.includes(lesson.key)) lesson.kanji.forEach((kanji) => picked.add(kanji));
  }
  const last = Math.max(-1, ...order.map((kanji, place) => (picked.has(kanji) ? place : -1)));
  return order.slice(0, last + 1);
}

/**
 * The kanji the learner counts as knowing: in each deck studied, everything up
 * to where they study now (what came before their start, what they learned,
 * what they are learning), and any kanji met in practice. A deck only looked
 * up in, nothing is studied in, adds nothing.
 */
export function knownKanji(sources: readonly Source[], schedule: Schedule): Set<string> {
  const known = new Set<string>();
  for (const source of sources) {
    if (!source.introduces && !source.pool) continue;
    upToWhereStudied(source).forEach((kanji) => known.add(kanji));
  }
  for (const state of schedule.states) {
    if (state.item.startsWith(KANJI_ITEM)) known.add(state.item.slice(KANJI_ITEM.length));
  }
  return known;
}

/** Whether this text is shown in kanji: it has none, or the script allows every one of them. */
function inKanji(text: string, script: Script, known: ReadonlySet<string>): boolean {
  if (script === 'kanji' || !containsKanji(text)) return true;
  return script === 'learnt' && Array.from(text).every((char) => !isKanji(char) || known.has(char));
}

/**
 * A word as the script writes it: a part in kanji it does not allow is its
 * furigana instead, as plain kana. A part without furigana stays as it is, as
 * there is no reading to put in its place. The same array when nothing changes.
 */
export function written(segments: RubySegment[], script: Script, known: ReadonlySet<string>): RubySegment[] {
  if (script === 'kanji') return segments;
  let changed = false;
  const result = segments.map((segment) => {
    if (!segment.ruby || inKanji(segment.text, script, known)) return segment;
    changed = true;
    return { text: segment.ruby, ruby: null };
  });
  return changed ? result : segments;
}

/** A word shown as plain text, where only its reading is at hand: in kanji, or else in kana whole. */
export function writtenWord(surface: string, reading: string | null | undefined, script: Script, known: ReadonlySet<string>): string {
  return reading && !inKanji(surface, script, known) ? reading : surface;
}
