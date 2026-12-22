import { ApiError } from '../api/client';
import * as storage from './storage';

/**
 * Network first, local copy second.
 *
 * The read goes to the server and the answer is written through to the local
 * store; if the server cannot be reached at all, the last copy is returned
 * instead. Doing this inside the API modules means every screen that reads the
 * data — and the sync engine, which reads it to refresh the copies — gets the
 * offline behaviour without knowing about it.
 *
 * Only a *network* failure falls back. A 404 or a 403 is a real answer from the
 * server and must be reported, not papered over with stale data.
 */
export async function cached<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
  const store = storage.currentStore();
  try {
    const fresh = await fetcher();
    await storage.write(key, fresh, null, store);
    return fresh;
  } catch (error) {
    if (error instanceof ApiError && error.isNetworkError) {
      const fallback = await storage.readData<T>(key);
      if (fallback !== null) return fallback;
    }
    throw error;
  }
}
