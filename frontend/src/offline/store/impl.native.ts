import * as SQLite from 'expo-sqlite';

import type { CacheMeta, CacheRow, LocalStore, OutboxOp } from './types';

/**
 * The local store on a phone: one SQLite file per account.
 *
 * SQLite rather than AsyncStorage because AsyncStorage on Android is itself a
 * SQLite database capped at 6 MB by default, and because the outbox wants real
 * ordering (an autoincrement key) and a transaction to remove a batch at once.
 * A file of its own per account makes signing out a single `DELETE`: nothing
 * of one learner is left behind for the next.
 */

const SCHEMA = `
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS cache (
  key      TEXT PRIMARY KEY NOT NULL,
  data     TEXT NOT NULL,
  saved_at INTEGER NOT NULL,
  etag     TEXT,
  bytes    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,
  op_id      TEXT NOT NULL UNIQUE,
  kind       TEXT NOT NULL,
  created_at TEXT NOT NULL,
  op         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY NOT NULL,
  value TEXT NOT NULL
);
`;

type CacheRecord = { key: string; data: string; saved_at: number; etag: string | null; bytes: number };

export class StoreClosedError extends Error {}

export async function openStore(name: string): Promise<LocalStore> {
  const file = `kantanji-${name}.db`;
  const raw = await SQLite.openDatabaseAsync(file);
  await raw.execAsync(SCHEMA);

  /*
   * Every call on this connection goes through one queue, one at a time.
   *
   * expo-sqlite runs its async calls on a pool of native threads. Fired
   * concurrently on one connection — which the first sync does, writing a
   * dozen decks while screens read — they can reset a statement while another
   * thread is using the connection, and the app dies with a SIGSEGV inside
   * `sqlite3_reset` (found on the emulator, not in a browser: IndexedDB
   * serialises for you). The same queue makes `close` safe: it waits for
   * whatever is in flight, and anything after it is refused with a JS error
   * instead of touching a freed connection.
   *
   * The cost is that local reads wait their turn. They take microseconds, so
   * nothing notices.
   */
  let tail: Promise<unknown> = Promise.resolve();
  let closed = false;
  function run<T>(work: (db: SQLite.SQLiteDatabase) => Promise<T>): Promise<T> {
    if (closed) return Promise.reject(new StoreClosedError(`Store ${name} is closed`));
    const next = tail.then(() => {
      if (closed) throw new StoreClosedError(`Store ${name} is closed`);
      return work(raw);
    });
    // The queue must survive a failed call, or one error would stop the store.
    tail = next.catch(() => undefined);
    return next;
  }
  async function shut(): Promise<void> {
    if (closed) return;
    const pending = tail;
    closed = true;
    await pending;
    await raw.closeAsync();
  }

  return {
    name,
    engine: 'sqlite',

    async getCache<T>(key: string) {
      const row = await run((db) =>
        db.getFirstAsync<CacheRecord>(
          'SELECT key, data, saved_at, etag, bytes FROM cache WHERE key = ?',
          [key],
        ),
      );
      if (!row) return null;
      return {
        key: row.key,
        data: JSON.parse(row.data) as T,
        savedAt: row.saved_at,
        etag: row.etag,
        bytes: row.bytes,
      } satisfies CacheRow<T>;
    },

    async putCache<T>(key: string, data: T, etag: string | null = null) {
      const text = JSON.stringify(data);
      await run((db) =>
        db.runAsync(
          `INSERT INTO cache (key, data, saved_at, etag, bytes) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET data = excluded.data, saved_at = excluded.saved_at,
             etag = excluded.etag, bytes = excluded.bytes`,
          [key, text, Date.now(), etag, text.length],
        ),
      );
    },

    async deleteCache(key: string) {
      await run((db) => db.runAsync('DELETE FROM cache WHERE key = ?', [key]));
    },

    async listCache(prefix = '') {
      const rows = await run((db) =>
        db.getAllAsync<Omit<CacheRecord, 'data'>>(
          // `substr` rather than LIKE, so a `_` or `%` in a key is not a wildcard.
          'SELECT key, saved_at, etag, bytes FROM cache WHERE substr(key, 1, ?) = ? ORDER BY key',
          [prefix.length, prefix],
        ),
      );
      return rows.map(
        (row): CacheMeta => ({ key: row.key, savedAt: row.saved_at, etag: row.etag, bytes: row.bytes }),
      );
    },

    async clearCache() {
      await run((db) => db.runAsync('DELETE FROM cache', []));
    },

    async addOutbox(op: OutboxOp) {
      await run((db) =>
        db.runAsync(
          'INSERT OR IGNORE INTO outbox (op_id, kind, created_at, op) VALUES (?, ?, ?, ?)',
          [op.op_id, op.kind, op.created_at, JSON.stringify(op)],
        ),
      );
    },

    async listOutbox() {
      const rows = await run((db) =>
        db.getAllAsync<{ op: string }>('SELECT op FROM outbox ORDER BY seq', []),
      );
      return rows.map((row) => JSON.parse(row.op) as OutboxOp);
    },

    async removeOutbox(opIds: string[]) {
      if (opIds.length === 0) return;
      // Inside the queue, so nothing else can slip into the transaction.
      await run((db) =>
        db.withTransactionAsync(async () => {
          for (const opId of opIds) {
            await db.runAsync('DELETE FROM outbox WHERE op_id = ?', [opId]);
          }
        }),
      );
    },

    async getMeta<T>(key: string) {
      const row = await run((db) =>
        db.getFirstAsync<{ value: string }>('SELECT value FROM meta WHERE key = ?', [key]),
      );
      return row ? (JSON.parse(row.value) as T) : null;
    },

    async setMeta<T>(key: string, value: T) {
      await run((db) =>
        db.runAsync(
          'INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value',
          [key, JSON.stringify(value)],
        ),
      );
    },

    close: shut,

    async destroy() {
      await shut();
      await SQLite.deleteDatabaseAsync(file);
    },
  };
}

/** Phones have no quota API; the database is limited only by free disk space. */
export async function storageEstimate(): Promise<{ usage: number; quota: number } | null> {
  return null;
}

/** App data on a phone is never evicted behind the user's back. */
export async function requestPersistence(): Promise<boolean | null> {
  return null;
}
