import type { CacheMeta, CacheRow, LocalStore, OutboxOp } from './types';

/**
 * The local store in a browser: one IndexedDB database per account.
 *
 * IndexedDB rather than `localStorage` (which is what AsyncStorage becomes on
 * the web) because localStorage is capped at about 5 MB, holds strings only and
 * blocks the page on every read and write. IndexedDB is asynchronous, stores
 * objects as they are, and is allowed a share of the disk rather than a fixed
 * few megabytes.
 *
 * Written against the bare API instead of a wrapper library: the three object
 * stores and five kinds of request below are the whole of what is needed.
 */

const VERSION = 1;

type CacheRecord = CacheRow & { data: unknown };
type OutboxRecord = { seq?: number; op_id: string; op: OutboxOp };

/** One IndexedDB request as a promise. */
function done<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

/** Resolves when a transaction has been committed, not merely queued. */
function committed(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error ?? new Error('IndexedDB transaction aborted'));
  });
}

function openDatabase(file: string): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB is not available'));
      return;
    }
    const request = indexedDB.open(file, VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains('cache')) db.createObjectStore('cache', { keyPath: 'key' });
      if (!db.objectStoreNames.contains('outbox')) {
        const outbox = db.createObjectStore('outbox', { keyPath: 'seq', autoIncrement: true });
        outbox.createIndex('op_id', 'op_id', { unique: true });
      }
      if (!db.objectStoreNames.contains('meta')) db.createObjectStore('meta', { keyPath: 'key' });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
    // Another tab still has an older version open; it will be asked to close.
    request.onblocked = () => undefined;
  });
}

export async function openStore(name: string): Promise<LocalStore> {
  const file = `kantanji-${name}`;
  const db = await openDatabase(file);
  // A newer tab upgrading the schema asks this one to let go.
  db.onversionchange = () => db.close();

  const store = (table: string, mode: IDBTransactionMode = 'readonly') =>
    db.transaction(table, mode).objectStore(table);

  return {
    name,
    engine: 'indexeddb',

    async getCache<T>(key: string) {
      const row = (await done(store('cache').get(key))) as CacheRecord | undefined;
      return row ? ({ ...row, data: row.data as T } satisfies CacheRow<T>) : null;
    },

    async putCache<T>(key: string, data: T, etag: string | null = null) {
      // Measured as JSON so the size shown in Settings means the same thing
      // on both platforms.
      const bytes = JSON.stringify(data)?.length ?? 0;
      const record: CacheRecord = { key, data, savedAt: Date.now(), etag, bytes };
      const tx = db.transaction('cache', 'readwrite');
      tx.objectStore('cache').put(record);
      await committed(tx);
    },

    async deleteCache(key: string) {
      const tx = db.transaction('cache', 'readwrite');
      tx.objectStore('cache').delete(key);
      await committed(tx);
    },

    async listCache(prefix = '') {
      const rows = (await done(store('cache').getAll())) as CacheRecord[];
      return rows
        .filter((row) => row.key.startsWith(prefix))
        .map(({ key, savedAt, etag, bytes }): CacheMeta => ({ key, savedAt, etag, bytes }))
        .sort((a, b) => a.key.localeCompare(b.key));
    },

    async clearCache() {
      const tx = db.transaction('cache', 'readwrite');
      tx.objectStore('cache').clear();
      await committed(tx);
    },

    async addOutbox(op: OutboxOp) {
      const tx = db.transaction('outbox', 'readwrite');
      const outbox = tx.objectStore('outbox');
      const existing = await done(outbox.index('op_id').getKey(op.op_id));
      if (existing === undefined) outbox.add({ op_id: op.op_id, op } satisfies OutboxRecord);
      await committed(tx);
    },

    async listOutbox() {
      // An autoincrement key iterates in insertion order — the order the
      // learner did things in, which is the order they must be replayed.
      const rows = (await done(store('outbox').getAll())) as OutboxRecord[];
      return rows.map((row) => row.op);
    },

    async removeOutbox(opIds: string[]) {
      if (opIds.length === 0) return;
      const tx = db.transaction('outbox', 'readwrite');
      const outbox = tx.objectStore('outbox');
      for (const opId of opIds) {
        const seq = await done(outbox.index('op_id').getKey(opId));
        if (seq !== undefined) outbox.delete(seq);
      }
      await committed(tx);
    },

    async getMeta<T>(key: string) {
      const row = (await done(store('meta').get(key))) as { key: string; value: T } | undefined;
      return row ? row.value : null;
    },

    async setMeta<T>(key: string, value: T) {
      const tx = db.transaction('meta', 'readwrite');
      tx.objectStore('meta').put({ key, value });
      await committed(tx);
    },

    async close() {
      db.close();
    },

    async destroy() {
      db.close();
      await new Promise<void>((resolve) => {
        const request = indexedDB.deleteDatabase(file);
        // Resolved on every outcome: a failed delete must not block signing out.
        request.onsuccess = () => resolve();
        request.onerror = () => resolve();
        request.onblocked = () => resolve();
      });
    },
  };
}

/** How much this origin is using and may use, in bytes, where the browser says. */
export async function storageEstimate(): Promise<{ usage: number; quota: number } | null> {
  try {
    const estimate = await navigator.storage?.estimate?.();
    if (!estimate || estimate.quota === undefined) return null;
    return { usage: estimate.usage ?? 0, quota: estimate.quota };
  } catch {
    return null;
  }
}

/**
 * Asks the browser not to evict this site's data under storage pressure.
 *
 * Without it, browser storage is "best effort": it can be cleared when the disk
 * fills up, and Safari clears it after seven days without a visit. Chrome grants
 * it silently to sites that are installed or used often; Firefox may ask.
 * Returns whether it is granted, or `null` where the browser cannot say.
 */
export async function requestPersistence(): Promise<boolean | null> {
  try {
    if (!navigator.storage?.persist) return null;
    if (await navigator.storage.persisted()) return true;
    return await navigator.storage.persist();
  } catch {
    return null;
  }
}
