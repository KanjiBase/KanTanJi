import AsyncStorage from '@react-native-async-storage/async-storage';

import { apiRequest } from '../api/client';
import { legacyPracticeChoice, type PreferenceKey, type PreferenceValue } from '../lib/preferences';
import { storeOf } from './db';
import { newId, queueChanged } from './outbox';
import { readStored, store, takePulled, type PulledPreference } from './preferenceStore';

/** One at a time: a pull must not write between a choice being kept and queued. */
let last: Promise<unknown> = Promise.resolve();
function inTurn<T>(work: () => Promise<T>): Promise<T> {
  const next = last.then(work, work);
  last = next.catch(() => undefined);
  return next;
}

/** Keep a choice on this device and, signed in, queue it for the others. */
export function writePreference<K extends PreferenceKey>(
  key: K,
  value: PreferenceValue<K>,
  userId: string | null,
  changedAt: number = Date.now(),
): Promise<void> {
  const local = storeOf(userId);
  return inTurn(async () => {
    if (!local) return;
    await store(await local, key, value, new Date(changedAt).toISOString(), userId ? newId() : null);
    if (userId) queueChanged({ quiet: true });
    listeners.forEach((listener) => listener());
  });
}

/** The choice as this device knows it, or `null` when none was ever made. */
export async function readPreference<K extends PreferenceKey>(
  key: K,
  userId: string | null,
): Promise<PreferenceValue<K> | null> {
  if ((key as PreferenceKey) === 'practice:all') await importLegacyChoice(userId);
  await last;
  const local = await storeOf(userId);
  return local ? ((await readStored(local, key))?.value ?? null) : null;
}

const listeners = new Set<() => void>();

/**
 * Called when a choice was made on this device, and when the account's have
 * been fetched, which is long before the sync fetching them is over. Returns
 * the unsubscribe function.
 */
export function onPreferencesChanged(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Fetch the account's choices; part of every sync's pull. */
export async function pullPreferences(userId: string): Promise<void> {
  const local = storeOf(userId);
  if (!local) return;
  const { preferences } = await apiRequest<{ preferences: PulledPreference[] }>('/preferences');
  await inTurn(async () => takePulled(await local, preferences));
  listeners.forEach((listener) => listener());
}

/** Where the Practise page's choice was kept before accounts had preferences. */
const LEGACY_PREFIX = '@kantanji/practiceChoice/';

async function importLegacyChoice(userId: string | null): Promise<void> {
  const legacyKey = `${LEGACY_PREFIX}${userId ?? 'guest'}`;
  const raw = await AsyncStorage.getItem(legacyKey);
  if (raw === null) return;
  const local = await storeOf(userId);
  if (!local) return;
  const legacy = legacyPracticeChoice(raw);
  if (legacy && (await readStored(local, 'practice:all')) === null) {
    await writePreference('practice:all', legacy.value, userId, legacy.at);
  }
  await AsyncStorage.removeItem(legacyKey);
}
