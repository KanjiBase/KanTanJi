import { following } from '../lib/deckProgress';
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
  const [list, schedule, choice, own, order] = await Promise.all([
    cachedDeckList(),
    readSchedule(),
    readPreference(`practice:${room?.id ?? 'all'}` as const, userId),
    room ? readPreference(`classDecks:${room.id}` as const, userId) : null,
    readPreference('order', userId),
  ]);
  const saved = await Promise.all((list ?? []).map((deck) => getOfflineDeck(deck.id)));
  const decks = saved.filter((deck): deck is DeckDetail => deck !== null);
  return { sources: sourcesOf(room, decks, choice, own, following(decks, schedule, order, language)), decks, schedule, language, size, now: Date.now() };
}
