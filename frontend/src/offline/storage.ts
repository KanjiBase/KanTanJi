import AsyncStorage from '@react-native-async-storage/async-storage';

/**
 * A small typed wrapper over AsyncStorage for cached server data.
 *
 * Everything here swallows its errors and returns `null`/`false` instead of
 * throwing. A cache is an optimisation: a corrupt entry, a full disk or a
 * browser with storage disabled must degrade to "no cache", never to a broken
 * render.
 *
 * Note this is only for *cached server data*. The three preference stores
 * (auth session, language, theme) predate this and keep their own keys.
 */

const PREFIX = '@kantanji/cache/';

/** Everything is stored with the time it was written, so the UI can show age. */
export type Cached<T> = {
  savedAt: number;
  data: T;
};

function fullKey(key: string): string {
  return `${PREFIX}${key}`;
}

export async function read<T>(key: string): Promise<Cached<T> | null> {
  try {
    const raw = await AsyncStorage.getItem(fullKey(key));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Cached<T>;
    // Guard against an entry written by an older shape.
    if (typeof parsed?.savedAt !== 'number' || !('data' in parsed)) return null;
    return parsed;
  } catch {
    return null;
  }
}

/** Just the payload, for callers that do not care how old it is. */
export async function readData<T>(key: string): Promise<T | null> {
  return (await read<T>(key))?.data ?? null;
}

export async function write<T>(key: string, data: T): Promise<boolean> {
  try {
    const entry: Cached<T> = { savedAt: Date.now(), data };
    await AsyncStorage.setItem(fullKey(key), JSON.stringify(entry));
    return true;
  } catch {
    return false;
  }
}

export async function remove(key: string): Promise<void> {
  try {
    await AsyncStorage.removeItem(fullKey(key));
  } catch {
    // nothing to do — the entry is unreachable either way
  }
}

/** Cache keys only, with the prefix stripped. */
export async function keys(): Promise<string[]> {
  try {
    const all = await AsyncStorage.getAllKeys();
    return all.filter((key) => key.startsWith(PREFIX)).map((key) => key.slice(PREFIX.length));
  } catch {
    return [];
  }
}

/** Approximate size in bytes of one entry, for the Settings screen. */
export async function sizeOf(key: string): Promise<number> {
  try {
    const raw = await AsyncStorage.getItem(fullKey(key));
    return raw ? raw.length : 0;
  } catch {
    return 0;
  }
}

/** Drops every cached entry. Called on sign-out. */
export async function clearAll(): Promise<void> {
  try {
    const all = await AsyncStorage.getAllKeys();
    const ours = all.filter((key) => key.startsWith(PREFIX));
    if (ours.length > 0) await AsyncStorage.multiRemove(ours);
  } catch {
    // leave it; the next sign-in overwrites what it needs
  }
}
