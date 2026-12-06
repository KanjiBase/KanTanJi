/**
 * The device's local database, whatever it is underneath.
 *
 * Two kinds of data live here and they are never mixed:
 *
 * - **cache** — copies of server-owned data (decks, the garden, homework). The
 *   device only reads these; a sync overwrites them with the server's version.
 * - **outbox** — things the learner did on the device (finished a practice,
 *   placed a lantern), in the order they did them, each with an id generated
 *   here. Sync sends them and removes each one once the server has answered.
 *
 * Plus a small **meta** table for bookkeeping such as "last synced at".
 *
 * Implemented twice — SQLite on a phone (`impl.native.ts`), IndexedDB in a
 * browser (`impl.web.ts`) — and once more in memory for when neither is
 * available. Everything above this interface is shared.
 */

export type CacheRow<T = unknown> = {
  key: string;
  data: T;
  /** When it was written, ms since the epoch. */
  savedAt: number;
  /** The server's ETag, when it sent one — lets a refresh ask "has this changed?". */
  etag: string | null;
  /** Approximate size on disk. */
  bytes: number;
};

export type CacheMeta = Omit<CacheRow, 'data'>;

/** One queued operation, exactly as it will be sent to `POST /sync`. */
export type OutboxOp = {
  op_id: string;
  kind: string;
  created_at: string;
  [field: string]: unknown;
};

export interface LocalStore {
  /** Which account this store belongs to. One store per account. */
  readonly name: string;
  /** What the store is built on — shown in Settings. */
  readonly engine: 'sqlite' | 'indexeddb' | 'memory';

  getCache<T>(key: string): Promise<CacheRow<T> | null>;
  putCache<T>(key: string, data: T, etag?: string | null): Promise<void>;
  deleteCache(key: string): Promise<void>;
  /** Everything cached, or everything under one key prefix, without the payloads. */
  listCache(prefix?: string): Promise<CacheMeta[]>;
  clearCache(): Promise<void>;

  /** Appends to the end of the queue. Adding an id that is already queued is a no-op. */
  addOutbox(op: OutboxOp): Promise<void>;
  /** The whole queue, oldest first. */
  listOutbox(): Promise<OutboxOp[]>;
  removeOutbox(opIds: string[]): Promise<void>;

  getMeta<T>(key: string): Promise<T | null>;
  setMeta<T>(key: string, value: T): Promise<void>;

  close(): Promise<void>;
  /** Closes and deletes the database itself. Signing out does this. */
  destroy(): Promise<void>;
}
