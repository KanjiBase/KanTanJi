/**
 * Karuta with your own cards: some of them lie on the table, a meaning or the
 * readings of one of them is called, and you take that card. A wrong card
 * costs nothing: the call stays until the right one is taken, and the table
 * fills up again from your other cards. A round is over after `calls` cards,
 * each a different one, which is what the server pays for
 * (`backend/app/services/karuta.py`).
 */
import { LEARNED } from './memory';

export type CallKind = 'meaning' | 'reading';
export type Call = { cardId: string; kind: CallKind; text: string };

/** What the game needs of a card. */
export type KarutaCard = {
  id: string;
  face: string;
  meanings: Record<string, string>;
  onyomi: string[];
  kunyomi: string[];
  /** How firmly its kanji is known (`lib/memory.ts`). */
  level?: number;
};

export type RoundState = {
  /** Card ids on the table, in their places. */
  table: string[];
  /** Cards still to come onto the table, in order. */
  deck: string[];
  call: Call | null;
  taken: string[];
  /** A wrong card was taken for this call. */
  missed: boolean;
  /** Calls still to come, this one included. */
  callsLeft: number;
};

export type Random = () => number;

/** What can be called for a card: its meaning in the learner's language, and its readings. */
export function callsOf(card: KarutaCard, language: string): Call[] {
  const out: Call[] = [];
  const meaning = card.meanings[language];
  if (meaning) out.push({ cardId: card.id, kind: 'meaning', text: meaning });
  const readings = [...card.onyomi, ...card.kunyomi];
  if (readings.length) out.push({ cardId: card.id, kind: 'reading', text: readings.join('・') });
  return out;
}

function shuffled<T>(items: T[], random: Random): T[] {
  const out = [...items];
  for (let index = out.length - 1; index > 0; index -= 1) {
    const other = Math.floor(random() * (index + 1));
    [out[index], out[other]] = [out[other], out[index]];
  }
  return out;
}

/** The cards a round can use: those that have something to call. */
/**
 * The cards a round can deal: with something to call out, and of a kanji the
 * learner has practised, as the server checks (`backend/app/services/karuta.py`).
 * A chest can bring a kanji not met yet; a call for it could only be guessed.
 */
export function playable<C extends KarutaCard>(cards: C[], language: string): C[] {
  return cards.filter((card) => (card.level ?? 0) >= LEARNED && callsOf(card, language).length > 0);
}

/**
 * The next call: one card on the table, by a meaning or readings no other card
 * on the table shares, so there is always exactly one right card.
 */
export function nextCall(table: string[], cards: Map<string, KarutaCard>, language: string, random: Random): Call | null {
  const onTable = table.flatMap((id) => {
    const card = cards.get(id);
    return card ? callsOf(card, language) : [];
  });
  const unique = onTable.filter(
    (call) => !onTable.some((other) => other.cardId !== call.cardId && other.kind === call.kind && other.text === call.text),
  );
  const pool = unique.length ? unique : onTable;
  return pool.length ? pool[Math.floor(random() * pool.length)] : null;
}

export function startRound(
  cards: KarutaCard[],
  { tableSize, calls, language, random }: { tableSize: number; calls: number; language: string; random: Random },
): RoundState {
  const order = shuffled(playable(cards, language), random).map((card) => card.id);
  const table = order.slice(0, tableSize);
  const byId = new Map(cards.map((card) => [card.id, card]));
  return {
    table,
    deck: order.slice(tableSize),
    call: nextCall(table, byId, language, random),
    taken: [],
    missed: false,
    callsLeft: Math.min(calls, order.length),
  };
}

/** Taking a card: the right one leaves the table and the next call comes; a wrong one changes nothing but `missed`. */
export function take(
  state: RoundState,
  cardId: string,
  cards: KarutaCard[],
  { language, random }: { language: string; random: Random },
): { state: RoundState; right: boolean } {
  if (!state.call || state.callsLeft <= 0) return { state, right: false };
  if (cardId !== state.call.cardId) return { state: { ...state, missed: true }, right: false };
  const [arriving, ...deck] = state.deck;
  const table = state.table.flatMap((id) => (id !== cardId ? [id] : arriving ? [arriving] : []));
  const callsLeft = state.callsLeft - 1;
  const byId = new Map(cards.map((card) => [card.id, card]));
  return {
    state: {
      table,
      deck,
      call: callsLeft > 0 ? nextCall(table, byId, language, random) : null,
      taken: [...state.taken, cardId],
      missed: false,
      callsLeft,
    },
    right: true,
  };
}
