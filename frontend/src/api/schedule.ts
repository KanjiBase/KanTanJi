import type { Schedule } from '../lib/schedule';
import { SCHEDULE_KEY } from '../offline/cache';
import * as storage from '../offline/storage';
import { apiConditionalGet, apiRequest } from './client';

/** Refresh the device's copy of what the learner knows; part of every sync. */
export async function fetchSchedule(): Promise<void> {
  const store = storage.currentStore();
  const local = await storage.read<Schedule>(SCHEDULE_KEY);
  const answer = await apiConditionalGet<Schedule>('/schedule', local?.etag ?? null);
  if (answer.changed) await storage.write(SCHEDULE_KEY, answer.data, answer.etag, store);
  // A 304 for a copy we no longer have: ask again, unconditionally.
  else if (!local) await storage.write(SCHEDULE_KEY, await apiRequest<Schedule>('/schedule'), null, store);
}
