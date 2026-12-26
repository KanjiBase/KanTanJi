import { sourcesOf, type Deal, type Library } from '../lib/today';
import type { Classroom, DeckDetail } from '../types';
import { cachedDeckList, getOfflineDeck } from './cache';
import { readPreference } from './preferences';
import { readSchedule } from './schedule';

/** Everything a set of cards is picked from, as the device has it. */
export async function readDeal(
  room: Classroom | null,
  { userId, language, size }: { userId: string | null; language: string | null; size: number },
): Promise<Deal & Library> {
  const [list, schedule, own, order, active] = await Promise.all([
    cachedDeckList(),
    readSchedule(),
    room ? readPreference(`classDecks:${room.id}` as const, userId) : null,
    readPreference('order', userId),
    readPreference('activeDecks', userId),
  ]);
  const saved = await Promise.all((list ?? []).map((deck) => getOfflineDeck(deck.id)));
  const decks = saved.filter((deck): deck is DeckDetail => deck !== null);
  const learning = { order, active };
  return { sources: sourcesOf(room, decks, own, learning), decks, schedule, language, size, now: Date.now(), room, learning };
}
