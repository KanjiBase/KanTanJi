import { sourcesOf, type Deal } from '../lib/today';
import type { Classroom, DeckDetail } from '../types';
import { cachedDeckList, getOfflineDeck } from './cache';
import { readPreference } from './preferences';
import { readSchedule } from './schedule';

/** Everything a set of cards is picked from, as the device has it. */
export async function readDeal(
  room: Classroom | null,
  { userId, language, size }: { userId: string | null; language: string | null; size: number },
): Promise<Deal> {
  const [list, schedule, choice] = await Promise.all([
    cachedDeckList(),
    readSchedule(),
    readPreference(`practice:${room?.id ?? 'all'}` as const, userId),
  ]);
  const decks = await Promise.all((list ?? []).map((deck) => getOfflineDeck(deck.id)));
  const sources = sourcesOf(room, decks.filter((deck): deck is DeckDetail => deck !== null), choice);
  return { sources, schedule, language, size, now: Date.now() };
}
