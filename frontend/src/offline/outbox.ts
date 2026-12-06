import { localStore, onStoreChange } from './db';
import type { OutboxOp } from './store/types';

export type { OutboxOp };

/**
 * The queue of things done on the device that the server has not seen yet.
 *
 * Append-only and ordered: an entry is added when the learner does something
 * (finishes a practice, moves a lantern) and removed only when the server has
 * answered for it — applied or rejected. Each one carries an id generated here,
 * which the server keeps a receipt for, so sending an entry twice is harmless.
 * That is what lets sync be "send everything until it is acknowledged" with no
 * cleverness about what might already have arrived.
 *
 * Entries are stored exactly as they will be sent. Fields the server does not
 * know (anything starting `local_`) are ignored by it and exist only for the
 * device's own bookkeeping, such as the temporary id of a garden item placed
 * offline.
 */

const listeners = new Set<() => void>();

function changed(): void {
  listeners.forEach((listener) => listener());
}

// A different account's queue is a different queue.
onStoreChange(changed);

/** Subscribe to "the queue changed". Returns the unsubscribe function. */
export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * A random version-4 UUID. Uses the platform's when there is one; React
 * Native's JS engine does not always provide `crypto.randomUUID`.
 */
export function newId(): string {
  const native = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto?.randomUUID;
  if (native) return native.call((globalThis as { crypto: unknown }).crypto);
  const hex = '0123456789abcdef';
  let out = '';
  for (let i = 0; i < 36; i += 1) {
    if (i === 8 || i === 13 || i === 18 || i === 23) out += '-';
    else if (i === 14) out += '4';
    else if (i === 19) out += hex[(Math.random() * 4) | 8];
    else out += hex[(Math.random() * 16) | 0];
  }
  return out;
}

export async function enqueue(kind: string, fields: Record<string, unknown>): Promise<OutboxOp> {
  const op: OutboxOp = { ...fields, op_id: newId(), kind, created_at: new Date().toISOString() };
  await (await localStore()).addOutbox(op);
  changed();
  return op;
}

export async function pending(): Promise<OutboxOp[]> {
  try {
    return await (await localStore()).listOutbox();
  } catch {
    return [];
  }
}

export async function acknowledge(opIds: string[]): Promise<void> {
  if (opIds.length === 0) return;
  await (await localStore()).removeOutbox(opIds);
  changed();
}
