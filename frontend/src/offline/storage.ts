import { localStore } from './db';
import type { LocalStore } from './store/types';

/**
 * A small typed helper over the local store's cache, for server data.
 *
 * Everything here swallows its errors and returns `null`/`false` instead of
 * throwing. A cache is an optimisation: a corrupt entry, a full disk or a
 * browser with storage disabled must degrade to "no cache", never to a broken
 * render.
 *
 * Preferences (the auth session, language, theme) are not in here: they stay in
 * AsyncStorage, because they must be readable before anyone is signed in and
 * so before any account's store is open.
 */

/** Everything is stored with the time it was written, so the UI can show age. */
export type Cached<T> = {
  savedAt: number;
  data: T;
  etag: string | null;
};

export async function read<T>(key: string): Promise<Cached<T> | null> {
  try {
    const row = await (await localStore()).getCache<T>(key);
    return row ? { savedAt: row.savedAt, data: row.data, etag: row.etag } : null;
  } catch {
    return null;
  }
}

/** Just the payload, for callers that do not care how old it is. */
export async function readData<T>(key: string): Promise<T | null> {
  return (await read<T>(key))?.data ?? null;
}

/**
 * The store of whoever is using the app now. Taken before a request and handed
 * to `write` with its answer: should somebody else have signed in meanwhile,
 * this one is closed and refuses it, rather than theirs taking it in.
 */
export function currentStore(): Promise<LocalStore> {
  return localStore();
}

export async function write<T>(
  key: string,
  data: T,
  etag: string | null,
  store: Promise<LocalStore>,
): Promise<boolean> {
  try {
    await (await store).putCache(key, data, etag);
    return true;
  } catch {
    return false;
  }
}

export async function remove(key: string): Promise<void> {
  try {
    await (await localStore()).deleteCache(key);
  } catch {
    // nothing to do — the entry is unreachable either way
  }
}

/** Cached entries under a prefix, without their payloads. */
export async function entries(prefix = ''): Promise<{ key: string; savedAt: number; bytes: number }[]> {
  try {
    return await (await localStore()).listCache(prefix);
  } catch {
    return [];
  }
}

/** Total size of everything cached, in bytes. */
export async function totalBytes(): Promise<number> {
  return (await entries()).reduce((total, entry) => total + entry.bytes, 0);
}
