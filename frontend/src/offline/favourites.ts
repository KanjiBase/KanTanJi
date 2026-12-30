import { apiRequest } from '../api/client';
import { storeOf } from './db';
import { readFavourites, starredItems, storeFavourite, takeFavourites, type Favourite } from './favouriteStore';
import { newId, queueChanged } from './outbox';

/** One at a time: a pull must not write between a star being kept and queued. */
let last: Promise<unknown> = Promise.resolve();
function inTurn<T>(work: () => Promise<T>): Promise<T> {
  const next = last.then(work, work);
  last = next.catch(() => undefined);
  return next;
}

/** The items starred, the latest first. */
export function readStarred(userId: string | null): Promise<string[]> {
  return inTurn(async () => {
    const store = await storeOf(userId);
    return store ? starredItems(await readFavourites(store)) : [];
  });
}

/** Star an item, or take its star off, on this device and, signed in, on the others. */
export function writeFavourite(item: string, starred: boolean, userId: string | null): Promise<void> {
  const local = storeOf(userId);
  return inTurn(async () => {
    const store = await local;
    if (!store) return;
    await storeFavourite(store, { item, starred, changed_at: new Date().toISOString() }, userId ? newId() : null);
    if (userId) queueChanged({ quiet: true });
  });
}

const listeners = new Set<() => void>();

/** Called when the account's favourites have been fetched. Returns the unsubscribe function. */
export function onFavouritesPulled(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Fetch the account's favourites; part of every sync's pull. */
export async function pullFavourites(userId: string): Promise<void> {
  const local = storeOf(userId);
  if (!local) return;
  const { favourites } = await apiRequest<{ favourites: Favourite[] }>('/favourites');
  await inTurn(async () => takeFavourites(await local, favourites));
  listeners.forEach((listener) => listener());
}
