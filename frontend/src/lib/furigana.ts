import type { RubySegment } from '../types';

/**
 * The `tango` furigana markup read into ruby segments, as
 * `backend/app/services/furigana.py` reads it (both held to
 * `data/furigana-fixtures.json`): `一<いち>年<ねん>` puts a reading over the run
 * of kanji before it, `＜一日＞＜ついたち＞` over an explicit group, in half- or
 * full-width brackets.
 */

const KANJI = /[㐀-䶿一-鿿豈-﫿]/u;
const BRACKET = /<([^<>]*)>/g;
const KANA_ONLY = /^[ぁ-ゖゝゞァ-ヺー-ヾ]+$/u;

const halfWidth = (text: string): string => text.replace(/[＜《]/g, '<').replace(/[＞》]/g, '>');

const hasKanji = (text: string): boolean => KANJI.test(text);

/** `text` as (what comes before, the run of kanji at its end); all of it when it ends in none. */
function splitTrailingKanji(text: string): [string, string] {
  const chars = Array.from(text);
  let index = chars.length;
  while (index > 0 && KANJI.test(chars[index - 1])) index -= 1;
  if (index === chars.length) return ['', text];
  return [chars.slice(0, index).join(''), chars.slice(index).join('')];
}

type Rule = {
  /** Whether a bracket's content is a reading for what comes before it. */
  isReading(content: string, base: string): boolean;
};

function parse(raw: string, rule: Rule): RubySegment[] {
  const text = halfWidth(raw);
  const segments: RubySegment[] = [];
  let pendingBase = '';
  let cursor = 0;

  const pushPlain = (value: string): void => {
    if (!value) return;
    const last = segments[segments.length - 1];
    if (last && last.ruby === null) last.text += value;
    else segments.push({ text: value, ruby: null });
  };

  for (const match of text.matchAll(BRACKET)) {
    const plain = text.slice(cursor, match.index);
    cursor = match.index + match[0].length;
    const content = match[1];

    if (hasKanji(content)) {
      pushPlain(pendingBase + plain);
      pendingBase = content;
      continue;
    }

    const base = pendingBase + plain;
    pendingBase = '';
    if (!base || !rule.isReading(content, base)) {
      pushPlain(base + (base ? match[0] : content));
      continue;
    }
    const [prefix, annotated] = splitTrailingKanji(base);
    pushPlain(prefix);
    segments.push({ text: annotated, ruby: content });
  }

  pushPlain(pendingBase + text.slice(cursor));
  return segments;
}

/** Furigana markup as ruby segments, exactly as the server reads a word. */
export function parseTango(raw: string): RubySegment[] {
  return parse(raw, { isReading: () => true });
}

/**
 * Any text that may carry furigana markup (a meaning, a note, a translation,
 * a field of an imported card) as ruby segments. Stricter than a word: only
 * kana in brackets after kanji is a reading, so `a <b> c` or `<i>` in a note
 * stays as it was written.
 */
export function parseRich(raw: string): RubySegment[] {
  return parse(raw, {
    isReading: (content, base) => KANA_ONLY.test(content) && KANJI.test(Array.from(base).at(-1) ?? ''),
  });
}

/** Whether a text has any furigana in it, so it needs ruby to be shown. */
export const hasFurigana = (segments: readonly RubySegment[]): boolean => segments.some((segment) => segment.ruby);
