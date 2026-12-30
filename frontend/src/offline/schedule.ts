import { EMPTY_SCHEDULE, withPractice, type Schedule } from '../lib/schedule';
import { SCHEDULE_KEY } from './cache';
import { pending } from './outbox';
import * as storage from './storage';
import type { LocalStore, OutboxOp } from './store/types';

/** What the learner knows by now: the last sync's copy, and what was practised since. */
export async function readSchedule(): Promise<Schedule> {
  // The queue first: a sync may end between the two, and what it takes off the
  // queue is in the copy by then. The other way round it would be in neither.
  const queue = await pending();
  const saved = await storage.readData<Schedule>(SCHEDULE_KEY);
  return withPractice(saved ?? EMPTY_SCHEDULE, queue);
}

/**
 * Take practice into the device's copy: a guest's, which goes nowhere else,
 * and what the server has just accepted, so nothing is missing between it
 * leaving the queue and the new copy arriving. Without an ETag, so the next
 * sync fetches the server's own version.
 */
export async function keepPractice(
  ops: OutboxOp[],
  store: Promise<LocalStore> = storage.currentStore(),
): Promise<void> {
  if (!ops.some((op) => op.kind === 'practice.finished')) return;
  const saved = await storage.readData<Schedule>(SCHEDULE_KEY);
  await storage.write(SCHEDULE_KEY, withPractice(saved ?? EMPTY_SCHEDULE, ops), null, store);
}
