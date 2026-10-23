import type { CacheMeta, CacheRow, LocalStore, OutboxOp } from './types';

/**
 * A store that forgets everything when the app closes.
 *
 * Used only when the real one cannot be opened — a private browser window with
 * storage blocked, say. The app then still works for the session, and nothing
 * else has to handle "there is no store".
 */
export function memoryStore(name: string): LocalStore {
  const cache = new Map<string, CacheRow>();
  const outbox: OutboxOp[] = [];
  const meta = new Map<string, unknown>();

  return {
    name,
    engine: 'memory',
    async getCache<T>(key: string) {
      return (cache.get(key) as CacheRow<T> | undefined) ?? null;
    },
    async putCache<T>(key: string, data: T, etag: string | null = null) {
      const bytes = JSON.stringify(data)?.length ?? 0;
      cache.set(key, { key, data, savedAt: Date.now(), etag, bytes });
    },
    async deleteCache(key: string) {
      cache.delete(key);
    },
    async listCache(prefix = '') {
      return [...cache.values()]
        .filter((row) => row.key.startsWith(prefix))
        .map(({ key, savedAt, etag, bytes }): CacheMeta => ({ key, savedAt, etag, bytes }));
    },
    async clearCache() {
      cache.clear();
    },
    async addOutbox(op: OutboxOp) {
      if (!outbox.some((item) => item.op_id === op.op_id)) outbox.push(op);
    },
    async listOutbox() {
      return [...outbox];
    },
    async removeOutbox(opIds: string[]) {
      const gone = new Set(opIds);
      for (let i = outbox.length - 1; i >= 0; i -= 1) {
        if (gone.has(outbox[i].op_id)) outbox.splice(i, 1);
      }
    },
    async getMeta<T>(key: string) {
      return (meta.get(key) as T | undefined) ?? null;
    },
    async setMeta<T>(key: string, value: T) {
      meta.set(key, value);
    },
    async close() {},
    async destroy() {
      cache.clear();
      outbox.length = 0;
      meta.clear();
    },
  };
}
