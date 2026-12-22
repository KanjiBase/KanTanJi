import type { PreferenceKey, PreferenceValue } from '../lib/preferences';
import type { LocalStore, OutboxOp } from './store/types';

/**
 * Preferences in one account's local store, and their place in its queue.
 *
 * Every function takes the store, so the rules can be checked without a
 * device (`scripts/check-focus.mts`); the app goes through `preferences.ts`.
 */

export const PREFERENCE_OP = 'preference.set';

export type StoredPreference<K extends PreferenceKey = PreferenceKey> = {
  value: PreferenceValue<K>;
  changed_at: string;
};

export type PulledPreference = StoredPreference & { key: PreferenceKey };

/** Kept beside the cache rather than in it: a guest's choices are nowhere else. */
const metaKey = (key: PreferenceKey) => `preference/${key}`;

async function queuedFor(store: LocalStore, key: PreferenceKey): Promise<OutboxOp[]> {
  return (await store.listOutbox()).filter((op) => op.kind === PREFERENCE_OP && op.key === key);
}

export function readStored<K extends PreferenceKey>(store: LocalStore, key: K): Promise<StoredPreference<K> | null> {
  return store.getMeta<StoredPreference<K>>(metaKey(key));
}

/**
 * Keep a choice, and queue it for the account's other devices when `opId` is
 * given (a guest has none). Only the last choice of each key matters, so it
 * takes the place of one still waiting.
 */
export async function store<K extends PreferenceKey>(
  local: LocalStore,
  key: K,
  value: PreferenceValue<K>,
  changedAt: string,
  opId: string | null,
): Promise<void> {
  await local.setMeta(metaKey(key), { value, changed_at: changedAt });
  if (opId === null) return;
  const overtaken = await queuedFor(local, key);
  await local.addOutbox({
    op_id: opId, kind: PREFERENCE_OP, created_at: changedAt, key, value, changed_at: changedAt,
  });
  if (overtaken.length > 0) await local.removeOutbox(overtaken.map((op) => op.op_id));
}

/**
 * Take over what the server has. It already weighed everything this device
 * handed in, so it is right about every key but one still waiting here.
 */
export async function takePulled(local: LocalStore, pulled: PulledPreference[]): Promise<void> {
  for (const { key, value, changed_at } of pulled) {
    if ((await queuedFor(local, key)).length > 0) continue;
    await local.setMeta(metaKey(key), { value, changed_at });
  }
}
