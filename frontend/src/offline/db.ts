import AsyncStorage from '@react-native-async-storage/async-storage';

import { openStore, requestPersistence, storageEstimate } from './store/impl';
import { memoryStore } from './store/memory';
import type { LocalStore } from './store/types';

/**
 * Which local store is open — one per account, plus one for guests.
 *
 * Everything that reads or writes local data asks here, so switching accounts
 * is one call (`activate`) and nothing else needs to know whose data it is
 * holding. A guest gets a store too: they can practise library decks offline,
 * they just have nothing to sync.
 */

const GUEST = 'guest';

let current: { name: string; store: Promise<LocalStore> } | null = null;
const listeners = new Set<() => void>();

/** Account ids are UUIDs, but the name ends up in a file name — keep it tame. */
function storeName(userId: string | null): string {
  return userId ? `u-${userId.replace(/[^A-Za-z0-9-]/g, '')}` : GUEST;
}

async function open(name: string): Promise<LocalStore> {
  try {
    return await openStore(name);
  } catch {
    // Storage blocked or unavailable: carry on for this session in memory.
    return memoryStore(name);
  }
}

/** Opens the store for this account (or the guest store), closing the previous one. */
export function activate(userId: string | null): Promise<LocalStore> {
  const name = storeName(userId);
  if (current?.name === name) return current.store;

  const previous = current;
  current = { name, store: open(name) };
  void previous?.store.then((store) => store.close()).catch(() => undefined);
  void forgetLegacyCache();
  listeners.forEach((listener) => listener());
  return current.store;
}

/** The open store. Opens the guest store if nobody has activated one yet. */
export function localStore(): Promise<LocalStore> {
  return current?.store ?? activate(null);
}

/** This account's store, or null when somebody else's is the open one by now. */
export function storeOf(userId: string | null): Promise<LocalStore> | null {
  if (!current && userId === null) return activate(null);
  return current?.name === storeName(userId) ? current.store : null;
}

/** Deletes the open store entirely — how signing out leaves nothing behind. */
export async function destroyActive(): Promise<void> {
  const closing = current;
  current = null;
  if (closing) {
    try {
      await (await closing.store).destroy();
    } catch {
      // Already gone or never opened; either way it holds nothing now.
    }
  }
  listeners.forEach((listener) => listener());
}

/** Called whenever a different store becomes the active one. */
export function onStoreChange(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export { requestPersistence, storageEstimate };

/**
 * The first offline mode kept its cache in AsyncStorage under this prefix. It
 * was only ever a cache, so it is dropped rather than migrated — the next sync
 * downloads everything again into the new store.
 */
const LEGACY_PREFIX = '@kantanji/cache/';
let legacyForgotten = false;

async function forgetLegacyCache(): Promise<void> {
  if (legacyForgotten) return;
  legacyForgotten = true;
  try {
    const keys = (await AsyncStorage.getAllKeys()).filter((key) => key.startsWith(LEGACY_PREFIX));
    if (keys.length > 0) await AsyncStorage.multiRemove(keys);
  } catch {
    // Nothing to do; it is unreachable either way.
  }
}
