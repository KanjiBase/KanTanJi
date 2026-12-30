/**
 * What the header says about syncing: nothing while all is well, as syncing
 * happens by itself. Only a problem, a sync that takes long, or answers kept
 * on the device that will not go by themselves (offline, or the sync policy
 * waits for Wi-Fi: then the badge is the way to sync now) earn a word.
 */
export type SyncBadge = 'signIn' | 'failed' | 'slow' | 'pending' | null;

/** After this long a sync is said to be still going. */
export const SLOW_SYNC_MS = 10_000;

export function syncBadge(state: {
  status: 'idle' | 'syncing' | 'error';
  problem: 'auth' | 'network' | 'server' | null;
  pendingCount: number;
  isOnline: boolean;
  /** Whether syncing happens by itself now (Settings → Sync automatically). */
  autoAllowed: boolean;
  /** How long the sync running now has run, in milliseconds; 0 when none runs. */
  syncingFor: number;
}): SyncBadge {
  if (state.problem === 'auth') return 'signIn';
  if (state.status === 'syncing') return state.syncingFor >= SLOW_SYNC_MS ? 'slow' : null;
  // A connection that went away is the offline icon's to say.
  if (state.status === 'error' && state.problem === 'server' && state.isOnline) return 'failed';
  return state.pendingCount > 0 && (!state.isOnline || !state.autoAllowed) ? 'pending' : null;
}
