// Client-side twin of kanjibase/domain/furigana.py — used to render words as
// ruby while typing and in diffs. The server stays authoritative for checks.

export interface Segment {
  base: string;
  ruby: string | null;
  group: boolean;
}

export interface Parsed {
  segments: Segment[];
  errors: string[];
}

const OPEN = new Set(["<", "＜"]);
const CLOSE = new Set([">", "＞"]);

export function parse(text: string): Parsed {
  const segments: Segment[] = [];
  const errors: string[] = [];
  let plain: string[] = [];
  const flush = () => {
    if (plain.length) segments.push({ base: plain.join(""), ruby: null, group: false });
    plain = [];
  };
  // Iterate by code point so surrogate pairs stay whole.
  const chars = Array.from(text);
  const joined = (a: number, b: number) => chars.slice(a, b).join("");
  const at = (i: number) => chars[i] ?? "";
  const close = (start: number) => {
    for (let i = start; i < chars.length; i++) {
      if (CLOSE.has(chars[i])) return i;
      if (OPEN.has(chars[i])) return -1;
    }
    return -1;
  };
  let i = 0;
  while (i < chars.length) {
    const c = chars[i];
    if (CLOSE.has(c)) {
      errors.push(`Unexpected closing bracket at position ${i + 1}.`);
      i++;
      continue;
    }
    if (!OPEN.has(c)) {
      plain.push(c);
      i++;
      continue;
    }
    const end = close(i + 1);
    if (end < 0) {
      errors.push(`Bracket opened at position ${i + 1} is never closed.`);
      plain.push(joined(i + 1, chars.length));
      break;
    }
    const inner = joined(i + 1, end);
    if (OPEN.has(at(end + 1))) {
      const end2 = close(end + 2);
      if (end2 < 0) {
        errors.push(`Bracket opened at position ${end + 2} is never closed.`);
        plain.push(inner);
        i = end + 1;
        continue;
      }
      const reading = joined(end + 2, end2);
      flush();
      if (!inner || !reading) errors.push(`Empty group <${inner}><${reading}>.`);
      segments.push({ base: inner, ruby: reading || null, group: true });
      i = end2 + 1;
      continue;
    }
    if (!plain.length) {
      errors.push(`Reading <${inner}> has no character in front of it.`);
      i = end + 1;
      continue;
    }
    const base = plain.pop()!;
    flush();
    if (!inner) errors.push(`Empty reading after ${base}.`);
    segments.push({ base, ruby: inner || null, group: false });
    i = end + 1;
  }
  flush();
  return { segments, errors };
}

export const surface = (text: string) => parse(text).segments.map((s) => s.base).join("");
export const reading = (text: string) =>
  parse(text)
    .segments.map((s) => s.ruby ?? s.base)
    .join("");

export const isKanji = (c: string) => /[一-龯㐀-䶿々〆〇]/u.test(c);
