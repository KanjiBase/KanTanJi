import type { FoundWord } from './words';

/** What the server found in an Anki export (`backend/app/models/anki.py`), and what the learner decides about it. */

export type AnkiAction = 'progress' | 'deck' | 'skip';

export type AnkiCounts = Record<
  'recognised' | 'unsure' | 'own' | 'incomplete' | 'phrases' | 'blank' | 'other',
  number
>;

export type AnkiDeck = {
  name: string;
  notes: number;
  /** Reviews of what is recognised, and of everything. */
  reviews: number;
  all_reviews: number;
  counts: AnkiCounts;
  suggested: AnkiAction;
  note_types: string[];
};

export type AnkiUnsure = {
  note: string;
  deck: string;
  surface: string;
  reading: string;
  meaning: string;
  candidates: FoundWord[];
};

export type AnkiFields = { word?: string | null; reading?: string | null; meaning?: string | null };
export type AnkiNoteType = { id: string; name: string; fields: Record<string, string>; chosen: AnkiFields };

export type AnkiPreview = {
  decks: AnkiDeck[];
  unsure: AnkiUnsure[];
  note_types: AnkiNoteType[];
  has_reviews: boolean;
};

export type AnkiResult = { decks: string[]; reviews: number; items: number };

/** What was decided so far; what is not in it is as suggested. */
export type AnkiDecisions = {
  actions: Record<string, AnkiAction>;
  titles: Record<string, string>;
  /** The language the meanings on a deck's cards are in, where it is not the learner's. */
  languages: Record<string, string>;
  /** The KanjiBase word a note is, or `null` for none of them. */
  words: Record<string, string | null>;
  fields: Record<string, AnkiFields>;
};

export const NOTHING_DECIDED: AnkiDecisions = { actions: {}, titles: {}, languages: {}, words: {}, fields: {} };

export const actionFor = (deck: AnkiDeck, decided: AnkiDecisions): AnkiAction => decided.actions[deck.name] ?? deck.suggested;

/** A deck of one's own can hold only what is a word with a reading and a meaning. */
export const canBeDeck = ({ counts }: AnkiDeck): boolean => counts.recognised + counts.unsure + counts.own > 0;

/** `KanTanJi::Elementary 2` as the server names the deck it makes. */
export const titleFor = (deck: AnkiDeck, decided: AnkiDecisions): string =>
  decided.titles[deck.name] ?? deck.name.replaceAll('::', ' · ').slice(-64);

/** The words still worth asking about: those of the decks that are taken. */
export const toDecide = (preview: AnkiPreview, decided: AnkiDecisions): AnkiUnsure[] => {
  const taken = new Set(preview.decks.filter((deck) => actionFor(deck, decided) !== 'skip').map((deck) => deck.name));
  return preview.unsure.filter((word) => taken.has(word.deck));
};

/** The note types of the decks that are taken. */
export const typesInUse = (preview: AnkiPreview, decided: AnkiDecisions): AnkiNoteType[] => {
  const used = new Set(
    preview.decks.filter((deck) => actionFor(deck, decided) !== 'skip').flatMap((deck) => deck.note_types),
  );
  return preview.note_types.filter((type) => used.has(type.id));
};

/** Every deck named with its action, so the server decides nothing the page did not show. */
export function choicesOf(preview: AnkiPreview | null, decided: AnkiDecisions, language: string) {
  return {
    decks: Object.fromEntries(
      (preview?.decks ?? []).map((deck) => {
        const action = actionFor(deck, decided);
        if (action !== 'deck') return [deck.name, { action }];
        return [deck.name, { action, title: titleFor(deck, decided).trim(), language: decided.languages[deck.name] ?? language }];
      }),
    ),
    words: decided.words,
    fields: decided.fields,
    language,
  };
}
