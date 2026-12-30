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

/** A run of text without furigana, in parts: those in kana where the word is written in kanji are marked. */
export type Span = { text: string; standIn: boolean };

/** A part of a word as shown; a text without furigana may say which of it stands in for kanji. */
export type ShownSegment = RubySegment & { spans?: Span[] };

/**
 * A word as the script writes it: a part in kanji it does not allow is its
 * furigana instead, as plain kana, joined with the plain text beside it, so
 * that `お伽噺` in kana is one word (`おとぎばなし`) a line cannot break in two;
 * `spans` keeps which kana stand in for kanji. A part without furigana stays as
 * it is, as there is no reading to put in its place. The same array when
 * nothing changes.
 */
export function written(segments: RubySegment[], script: Script, known: ReadonlySet<string>): ShownSegment[] {
  if (script === 'kanji') return segments;
  if (segments.every((segment) => !segment.ruby || inKanji(segment.text, script, known))) return segments;
  const result: ShownSegment[] = [];
  for (const segment of segments) {
    const standIn = Boolean(segment.ruby) && !inKanji(segment.text, script, known);
    if (segment.ruby && !standIn) {
      result.push(segment);
      continue;
    }
    const span: Span = { text: standIn ? segment.ruby! : segment.text, standIn };
    const last = result[result.length - 1];
    if (last?.spans) {
      last.text += span.text;
      last.spans.push(span);
    } else {
      result.push({ text: span.text, ruby: null, spans: [span] });
    }
  }
  return result;
}

/** A word shown as plain text, where only its reading is at hand: in kanji, or else in kana whole. */
export function writtenWord(surface: string, reading: string | null | undefined, script: Script, known: ReadonlySet<string>): string {
  return reading && !inKanji(surface, script, known) ? reading : surface;
}
