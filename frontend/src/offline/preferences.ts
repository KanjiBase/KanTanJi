import AsyncStorage from '@react-native-async-storage/async-storage';

import { apiRequest } from '../api/client';
import { legacyPracticeChoice, type PreferenceKey, type PreferenceValue } from '../lib/preferences';
import { localStore } from './db';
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
  return inTurn(async () => {
    await store(await localStore(), key, value, new Date(changedAt).toISOString(), userId ? newId() : null);
    if (userId) queueChanged({ quiet: true });
  });
}

/** The choice as this device knows it, or `null` when none was ever made. */
export async function readPreference<K extends PreferenceKey>(
  key: K,
  userId: string | null,
): Promise<PreferenceValue<K> | null> {
  if ((key as PreferenceKey) === 'practice:all') await importLegacyChoice(userId);
  await last;
  return (await readStored(await localStore(), key))?.value ?? null;
}

/** Fetch the account's choices; part of every sync's pull. */
export async function pullPreferences(): Promise<void> {
  const { preferences } = await apiRequest<{ preferences: PulledPreference[] }>('/preferences');
  await inTurn(async () => takePulled(await localStore(), preferences));
}

/** Where the Practise page's choice was kept before accounts had preferences. */
const LEGACY_PREFIX = '@kantanji/practiceChoice/';

async function importLegacyChoice(userId: string | null): Promise<void> {
  const legacyKey = `${LEGACY_PREFIX}${userId ?? 'guest'}`;
  const raw = await AsyncStorage.getItem(legacyKey);
  if (raw === null) return;
  const legacy = legacyPracticeChoice(raw);
  if (legacy && (await readStored(await localStore(), 'practice:all')) === null) {
    await writePreference('practice:all', legacy.value, userId, legacy.at);
  }
  await AsyncStorage.removeItem(legacyKey);
}
