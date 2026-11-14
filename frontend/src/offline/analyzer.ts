import { meaningOf } from '../lib/meaning';
import type {
  AnalyzedToken,
  AnalyzeResult,
  DeckDetail,
  KanjiSummary,
  ReadingCandidate,
  RubySegment,
  VocabItem,
} from '../types';
import { deckVocab } from './generators';
import { containsKanji, isKanaEntry, isKanji } from './kana';

/**
 * Port of `backend/app/services/text_analyzer.py`.
 *
 * Scans text left to right always taking the longest word that matches at the
 * current position, so 一年生 reads いちねんせい rather than 一 + 年 + 生.
 * Anything that does not match falls back to per-character readings, which is
 * why a reading can be a list of candidates: without a morphological analyser
 * there is no way to tell which on/kun reading a lone character takes.
 *
 * The dictionary comes from decks saved for offline use rather than from the
 * server. With a single library deck, a saved deck *is* the library.
 */

const MAX_WORD_LENGTH = 12;

/** Some entries list several spellings in one row: 日本、日本 read にほん、にっぽん. */
const FORM_SEPARATOR = '、';
/** Others mark an optional prefix: (お)水 is written both 水 and お水. */
const OPTIONAL_OPEN = '(';
const OPTIONAL_CLOSE = ')';

function surfaceOf(segments: RubySegment[]): string {
  return segments.map((segment) => segment.text).join('');
}

function readingOf(segments: RubySegment[]): string {
  return segments.map((segment) => segment.ruby ?? segment.text).join('');
}

/** Split ruby segments at `、` into one list per spelling. */
function splitForms(segments: RubySegment[]): RubySegment[][] {
  const forms: RubySegment[][] = [];
  let current: RubySegment[] = [];

  for (const segment of segments) {
    if (segment.ruby !== null || !segment.text.includes(FORM_SEPARATOR)) {
      current.push(segment);
      continue;
    }
    const parts = segment.text.split(FORM_SEPARATOR);
    const head = parts[0];
    const rest = parts.slice(1);
    if (head) current.push({ text: head, ruby: null });
    forms.push(current);
    for (const middle of rest.slice(0, -1)) {
      forms.push(middle ? [{ text: middle, ruby: null }] : []);
    }
    const tail = rest[rest.length - 1];
    current = tail ? [{ text: tail, ruby: null }] : [];
  }

  forms.push(current);
  return forms.filter((form) => form.length > 0);
}

/** For `(お)水`, the two ways it actually appears: `お水` and `水`. */
function withoutOptional(segments: RubySegment[]): RubySegment[][] | null {
  if (!segments.some((s) => s.ruby === null && s.text.includes(OPTIONAL_OPEN))) return null;

  const kept: RubySegment[] = [];
  const dropped: RubySegment[] = [];
  for (const segment of segments) {
    if (segment.ruby !== null || !segment.text.includes(OPTIONAL_OPEN)) {
      kept.push(segment);
      dropped.push(segment);
      continue;
    }
    // Plain text only, so removing the group cannot orphan a reading.
    kept.push({
      text: segment.text.split(OPTIONAL_OPEN).join('').split(OPTIONAL_CLOSE).join(''),
      ruby: null,
    });
    const stripped = segment.text.replace(/\([^)]*\)/g, '');
    if (stripped) dropped.push({ text: stripped, ruby: null });
  }
  return [kept, dropped].filter((form) => form.length > 0);
}

type Spelling = { surface: string; reading: string; segments: RubySegment[] };

/** Every way one vocabulary row can appear in running text. */
export function spellings(item: VocabItem): Spelling[] {
  const results: Spelling[] = [];
  const seen = new Set<string>();

  for (const form of splitForms(item.segments)) {
    for (const variant of withoutOptional(form) ?? [form]) {
      const surface = surfaceOf(variant);
      if (!surface || seen.has(surface)) continue;
      seen.add(surface);
      results.push({ surface, reading: readingOf(variant), segments: variant });
    }
  }

  return results.length > 0
    ? results
    : [{ surface: item.surface, reading: item.reading, segments: item.segments }];
}

type DictionaryEntry = { reading: string; segments: RubySegment[]; item: VocabItem };

function buildDictionary(vocab: VocabItem[]): Map<string, DictionaryEntry[]> {
  const dictionary = new Map<string, DictionaryEntry[]>();
  for (const item of vocab) {
    for (const { surface, reading, segments } of spellings(item)) {
      // Only spellings containing kanji are indexed — matching a pure-kana word
      // would put furigana on kana that needs none.
      if (!containsKanji(surface) || surface.length > MAX_WORD_LENGTH) continue;
      const entries = dictionary.get(surface) ?? [];
      if (entries.some((entry) => entry.reading === reading)) continue;
      entries.push({ reading, segments, item });
      dictionary.set(surface, entries);
    }
  }
  return dictionary;
}

function kanjiReadings(decks: DeckDetail[]): Map<string, { kunyomi: string[]; onyomi: string[] }> {
  const readings = new Map<string, { kunyomi: string[]; onyomi: string[] }>();
  for (const deck of decks) {
    for (const entry of deck.entries) {
      // The kana section is not a kanji and has no readings.
      if (isKanaEntry(entry)) continue;
      if (!readings.has(entry.kanji)) {
        readings.set(entry.kanji, { kunyomi: entry.kunyomi, onyomi: entry.onyomi });
      }
    }
  }
  return readings;
}

export function analyzeOffline(
  text: string,
  decks: DeckDetail[],
  language?: string | null,
): AnalyzeResult {
  // Explicit: handing `deckVocab` straight to flatMap would pass the array
  // index as its options.
  const dictionary = buildDictionary(decks.flatMap((deck) => deckVocab(deck)));
  const readings = kanjiReadings(decks);
  const longest = Math.max(0, ...[...dictionary.keys()].map((surface) => surface.length));

  const tokens: AnalyzedToken[] = [];
  const occurrences = new Map<string, number>();
  let pending = '';
  let matchedWords = 0;
  let index = 0;

  const flush = () => {
    if (!pending) return;
    tokens.push({
      kind: 'text',
      surface: pending,
      reading: null,
      segments: [],
      candidates: [],
      imi: null,
      known: true,
    });
    pending = '';
  };

  const count = (char: string) => {
    if (isKanji(char)) occurrences.set(char, (occurrences.get(char) ?? 0) + 1);
  };

  while (index < text.length) {
    let matched: { surface: string; entries: DictionaryEntry[] } | null = null;
    for (let length = Math.min(longest, text.length - index); length > 0; length -= 1) {
      const candidate = text.slice(index, index + length);
      const entries = dictionary.get(candidate);
      if (entries) {
        matched = { surface: candidate, entries };
        break;
      }
    }

    if (matched) {
      flush();
      const primary = matched.entries[0];
      tokens.push({
        kind: 'word',
        surface: matched.surface,
        reading: primary.reading,
        segments: primary.segments,
        candidates: matched.entries.map(
          (entry): ReadingCandidate => ({
            reading: entry.reading,
            imi: meaningOf(entry.item, language),
            vocab_id: entry.item.id,
            deck_id: entry.item.deck_id,
          }),
        ),
        imi: meaningOf(primary.item, language),
        known: true,
      });
      matchedWords += 1;
      for (const char of matched.surface) count(char);
      index += matched.surface.length;
      continue;
    }

    const char = text[index];
    if (isKanji(char)) {
      flush();
      const entry = readings.get(char);
      const all = entry ? [...entry.onyomi, ...entry.kunyomi] : [];
      tokens.push({
        kind: 'kanji',
        surface: char,
        reading: all[0] ?? null,
        segments: [{ text: char, ruby: all[0] ?? null }],
        candidates: all.map(
          (reading): ReadingCandidate => ({
            reading,
            imi: null,
            vocab_id: null,
            deck_id: null,
          }),
        ),
        imi: null,
        known: readings.has(char),
      });
      count(char);
    } else {
      pending += char;
    }
    index += 1;
  }

  flush();

  const kanji: KanjiSummary[] = [...occurrences.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([character, count]) => ({
      character,
      kunyomi: readings.get(character)?.kunyomi ?? [],
      onyomi: readings.get(character)?.onyomi ?? [],
      known: readings.has(character),
      occurrences: count,
    }));

  return {
    tokens,
    kanji,
    total_kanji: [...occurrences.values()].reduce((total, n) => total + n, 0),
    distinct_kanji: occurrences.size,
    unknown_kanji: kanji.filter((item) => !item.known).length,
    matched_words: matchedWords,
  };
}
