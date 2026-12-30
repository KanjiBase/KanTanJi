import { containsKanji, isKanji, normaliseReading, toHiragana } from '../offline/kana';
import type { AnalyzeResult, DeckDetail, DeckMeta, RubySegment, VocabItem } from '../types';

/** What adding a word met somewhere else is made of: reading the text, and the word as a deck stores it. */

/** Longer than this a text holds words rather than being one; sooner if it mixes scripts. */
const LONGEST_WORD = 12;
const LONGEST_MIXED_WORD = 7;
/** A selection can be a whole page; this much of it is looked through. */
export const MAX_TEXT = 500;

const QUOTES = /^[\s"'„“”‚‘’「」『』（）()【】、。，．,.!?！？…・]+|[\s"'„“”‚‘’「」『』（）【】、。，．,.!?！？…・]+$/g;

/** Selected or pasted text without what surrounded it. */
export function cleanText(text: string): string {
  return text.replace(/\s+/g, ' ').trim().slice(0, MAX_TEXT).replace(QUOTES, '');
}

/** Whether a text is more than one word. Ask before `cleanText`, which takes a sentence's end off. */
export function isPassage(text: string): boolean {
  const trimmed = text.trim();
  // を is only ever a particle, so there is a word before it.
  if (/[\s。、！？!?]|.を/.test(trimmed)) return true;
  const oneScript = /^([一-鿿々]+|[ァ-ヺー]+|[ぁ-ゖー]+)$/.test(trimmed);
  return trimmed.length > (oneScript ? LONGEST_WORD : LONGEST_MIXED_WORD);
}

/**
 * The words of a passage, each once and in order: those the dictionary knows,
 * and runs of kanji it does not. Kana between them cannot be told apart
 * without a dictionary of every word, so it is left for the learner to type.
 */
export function wordsOf(passage: Pick<AnalyzeResult, 'tokens'>): string[] {
  const words: string[] = [];
  let run = '';
  for (const token of passage.tokens) {
    if (token.kind === 'kanji') {
      run += token.surface;
      continue;
    }
    if (run) words.push(run);
    run = '';
    if (token.kind === 'word') words.push(token.surface);
  }
  if (run) words.push(run);
  return [...new Set(words)];
}

type Piece = { text: string; kanji: boolean };

function pieces(surface: string): Piece[] {
  const found: Piece[] = [];
  for (const char of surface) {
    const last = found[found.length - 1];
    // 々 repeats the kanji before it, so it is read with it.
    const kanji = isKanji(char) || (char === '々' && last?.kanji === true);
    if (last?.kanji === kanji) last.text += char;
    else found.push({ text: char, kanji });
  }
  return found;
}

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/**
 * A word and its reading as furigana markup: `食<た>べる`, `<学校><がっこう>`.
 *
 * The kana in the word is found in the reading, and what is between belongs to
 * the kanji. Where that fails (a typo, an irregular reading) the reading goes
 * over the whole word, which is right for either.
 */
export function tangoOf(surface: string, reading: string): string {
  if (!containsKanji(surface)) return surface;
  const kana = normaliseReading(reading);
  const parts = pieces(surface);
  const pattern = parts.map((part) => (part.kanji ? '(.+?)' : escaped(toHiragana(part.text)))).join('');
  const match = new RegExp(`^${pattern}$`).exec(toHiragana(kana));
  if (!match) return `<${surface}><${kana}>`;
  let group = 0;
  return parts
    .map((part) => {
      if (!part.kanji) return part.text;
      group += 1;
      return part.text.length === 1 ? `${part.text}<${match[group]}>` : `<${part.text}><${match[group]}>`;
    })
    .join('');
}

/**
 * The data writes furigana in half- and full-width brackets alike (`防＜ふせ＞ぐ`),
 * as `backend/app/services/furigana.py` reads it: one kind from here on.
 */
const halfWidth = (tango: string): string => tango.replace(/[＜《]/g, '<').replace(/[＞》]/g, '>');

/** Furigana markup without the furigana. */
export const surfaceOfTango = (tango: string): string =>
  halfWidth(tango).replace(/<([^<>]*)><[^<>]*>/g, '$1').replace(/<[^<>]*>/g, '').trim();

/** Furigana markup read out: the furigana in place of what it is over. */
export const readingOfTango = (tango: string): string =>
  halfWidth(tango).replace(/<[^<>]*><([^<>]*)>/g, '$1').replace(/[^<>]<([^<>]*)>/gu, '$1').trim();

/** What keeps a word from being added. */
export type WordProblem = 'word' | 'reading' | 'meaning' | null;

export function wordProblem(surface: string, reading: string, meaning: string): WordProblem {
  if (!surface.trim()) return 'word';
  if (containsKanji(surface) && (!reading.trim() || !/^[ぁ-ゖァ-ヺー]+$/.test(normaliseReading(reading)))) return 'reading';
  return meaning.trim() ? null : 'meaning';
}

/** A KanjiBase word, from the server or from a course on the device. */
export type FoundWord = {
  kb_entity_id: string;
  tango: string;
  surface: string;
  reading: string;
  segments: RubySegment[];
  meanings: Record<string, string>;
  exact: boolean;
};

type Meaning = { language: string; text: string };

/** Its meaning in `language`, or in the first it has one in. */
export function foundMeaning(word: FoundWord, language: string): Meaning | null {
  const [other] = Object.keys(word.meanings).filter((one) => word.meanings[one]);
  const found = word.meanings[language] ? language : other;
  return found === undefined ? null : { language: found, text: word.meanings[found] };
}

/** The meaning to send: the learner's where they gave one, else KanjiBase's under its own language. */
export function meaningToSend(typed: string, language: string, theirs: FoundWord | null): Meaning | null {
  const own = typed.trim() ? { language, text: typed.trim() } : null;
  if (!theirs) return own;
  return theirs.meanings[language] ? foundMeaning(theirs, language) : own ?? foundMeaning(theirs, language);
}

const isWritten = (word: VocabItem, query: string) =>
  word.surface === query || toHiragana(normaliseReading(word.reading)) === toHiragana(normaliseReading(query));

/** What the downloaded decks know of a word from KanjiBase: only exact matches, each once. */
export function findInDecks(query: string, decks: DeckDetail[]): FoundWord[] {
  const found = new Map<string, FoundWord>();
  for (const word of decks.flatMap((deck) => deck.entries.flatMap((entry) => entry.vocab))) {
    const name = `${word.surface}/${word.reading}`;
    // An own deck's copy may hold the learner's text, not KanjiBase's.
    if (!word.library || !word.kb_entity_id || found.has(name) || !isWritten(word, query)) continue;
    found.set(name, {
      kb_entity_id: word.kb_entity_id,
      tango: word.tango_raw,
      surface: word.surface,
      reading: word.reading,
      segments: word.segments,
      meanings: word.meanings ?? {},
      exact: true,
    });
  }
  return [...found.values()];
}

/** The decks a word can be added to: imported or made here, and the learner's own. The server checks. */
export const ownDecks = (decks: DeckMeta[]): DeckMeta[] =>
  decks.filter((deck) => deck.is_owner && deck.kind === 'personal');

/** A deck that takes words; `isNew` until the server has made it. */
export type TargetDeck = { id: string; title: string; isNew: boolean };

/** Where a word can go: the account's own decks, then those waiting here to be made. */
export function targetDecks(decks: DeckMeta[], queued: Record<string, unknown>[]): TargetDeck[] {
  const targets = new Map<string, TargetDeck>(
    ownDecks(decks).map((deck) => [deck.id, { id: deck.id, title: deck.title, isNew: false }]),
  );
  for (const { deck_id: id, new_deck_title: title } of queued) {
    if (typeof id === 'string' && typeof title === 'string' && !targets.has(id)) targets.set(id, { id, title, isNew: true });
  }
  return [...targets.values()];
}
