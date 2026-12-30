import { fetchCollection } from '../api/cards';
import { ApiError, apiRequest } from '../api/client';
import { fetchDeck, listDecks } from '../api/decks';
import { fetchGarden, fetchShop, listChests } from '../api/garden';
import { fetchSchedule } from '../api/schedule';
import { keepStrokes } from '../api/strokes';
import { refreshMyStats } from '../api/stats';
import { fetchCurriculum, listAssignments, listAvailableTests, listClassrooms } from '../api/teaching';
import type { GardenState } from '../types';
import { GARDEN_KEY, pruneCurricula, pruneDecks, pruneMyStats } from './cache';
import { localStore } from './db';
import { focusedClass } from '../lib/focus';
import { drawableKanji, drawSet } from '../lib/today';
import { readDeal } from './deal';
import { pullFavourites } from './favourites';
import { acknowledge, changesData, pending, type OutboxOp } from './outbox';
import { pullPreferences, readPreference } from './preferences';
import { keepPractice } from './schedule';
import * as storage from './storage';
import { syncTurns, type SyncRequest } from './syncTurns';

/**
 * Sync: hand in what the device did, then bring its copies up to date.
 *
 * **Push** sends the outbox to `POST /sync` in batches, oldest first. Every
 * entry the server answers for — applied *or* rejected — is removed; nothing
 * is retried "later", because a rejection never gets better with time. If the
 * request itself fails (no connection, server down), nothing is removed and
 * the next sync simply sends the same entries again: the server keeps a receipt
 * per entry, so a repeat is answered rather than applied twice.
 *
 * **Pull** refreshes the snapshots: the deck list, every deck in it (each with
 * `If-None-Match`, so unchanged decks cost an empty 304), the garden and shop,
 * the kinds of chest and the card collection (also with `If-None-Match`), the
 * classes and their curricula, what the learner knows by now (the schedule) and
 * how the kanji to draw next are written, the homework and test lists, what the
 * account chose and starred on its other devices, and *My progress* for every period, for all study and for the class
 * being studied for. Decks that left the list are deleted, with the progress
 * views saved for them.
 *
 * Push always runs before pull, so the garden that comes back already includes
 * what was just handed in.
 */

const BATCH = 100;
/** How many kanji drawn before, from decks no longer being learned, can be drawn again offline. */
const DRAW_AHEAD = 60;
const LAST_SYNC_KEY = 'sync/lastSyncedAt';

/** A queued change the server refused, with the reason it gave. */
export type SyncNotice = { opId: string; kind: string; reason: string };

export type SyncReport = {
  pushed: number;
  /** Whether anything but preferences and favourites was among them. */
  pushedWork: boolean;
  rejected: SyncNotice[];
  pulled: boolean;
  /** Bamboo the server actually paid for synced practice. */
  bambooAwarded: number;
  /** Chests the synced practice earned, by completing a streak. */
  chestsAwarded: number;
  /** Chests the synced practice was given (the practice chest), by chest id. */
  chestsGiven: Record<string, number>;
};

/** Signed out or the session expired: the queue is kept for the next sign-in. */
export class SyncAuthError extends Error {}

type OperationResult = {
  op_id: string;
  kind: string;
  status: 'applied' | 'rejected';
  replayed: boolean;
  reason: string | null;
  bamboo_awarded: number;
  streak?: { chests_awarded: number } | null;
  /** The chest this practice was given; missing from an older server. */
  chest_awarded?: string | null;
};

type SyncResponse = { results: OperationResult[]; garden: GardenState; server_time: string };

/** Strip the device-only bookkeeping before an entry goes on the wire. */
function wire(op: OutboxOp): Record<string, unknown> {
  return Object.fromEntries(Object.entries(op).filter(([field]) => !field.startsWith('local_')));
}

async function push(report: SyncReport): Promise<void> {
  // Re-read the queue after every batch: the learner may be adding to it.
  for (let guard = 0; guard < 50; guard += 1) {
    const store = storage.currentStore();
    const queue = (await pending()).slice(0, BATCH);
    if (queue.length === 0) return;

    const response = await apiRequest<SyncResponse>('/sync', {
      method: 'POST',
      body: { operations: queue.map(wire) },
    });

    const answered = new Set<string>();
    for (const result of response.results) {
      answered.add(result.op_id);
      if (result.status === 'rejected') {
        report.rejected.push({
          opId: result.op_id,
          kind: result.kind,
          reason: result.reason ?? '',
        });
      } else {
        report.bambooAwarded += result.bamboo_awarded ?? 0;
        report.chestsAwarded += result.streak?.chests_awarded ?? 0;
        // A replay gives nothing new: the chest came with the first answer.
        if (result.chest_awarded && !result.replayed) {
          report.chestsGiven[result.chest_awarded] = (report.chestsGiven[result.chest_awarded] ?? 0) + 1;
        }
      }
    }
    // An entry so malformed the server could not read its id comes back with
    // an empty one; it is the one in the same position in the batch.
    response.results.forEach((result, index) => {
      if (!result.op_id && queue[index]) answered.add(queue[index].op_id);
    });

    // The garden in the response already reflects every applied entry, so it
    // replaces the local copy in the same step the entries leave the queue.
    await storage.write(GARDEN_KEY, response.garden, null, store);
    const settled = queue.filter((op) => answered.has(op.op_id));
    const applied = new Set(response.results.filter((result) => result.status === 'applied').map((result) => result.op_id));
    await keepPractice(settled.filter((op) => applied.has(op.op_id)), store);
    await acknowledge(settled);
    report.pushedWork ||= settled.some(changesData);
    report.pushed += answered.size;

    // Nothing acknowledged would loop forever on the same batch.
    if (answered.size === 0) return;
  }
}

async function pull(userId: string | null): Promise<void> {
  const decks = await listDecks();
  for (const deck of decks) {
    try {
      await fetchDeck(deck.id);
    } catch (error) {
      // One deck failing (deleted a moment ago, say) must not stop the rest.
      if (error instanceof ApiError && error.isNetworkError) throw error;
    }
  }
  const deckIds = new Set(decks.map((deck) => deck.id));
  await pruneDecks(deckIds);

  if (!userId) return;
  // Which class's progress to save depends on both.
  const [classrooms] = await Promise.all([listClassrooms(), pullPreferences(userId), pullFavourites(userId)]);
  const focused = focusedClass(classrooms, await readPreference('focus', userId));
  await Promise.all([
    fetchGarden(),
    fetchShop(),
    listChests(),
    // Re-checked by ETag every time, so the collection can be looked through
    // offline without having been opened first.
    fetchCollection(),
    fetchSchedule(),
    listAssignments(),
    listAvailableTests(),
    // After the push above, so it already counts the practice just handed in.
    refreshMyStats(focused?.id ?? null),
  ]);
  const deal = await readDeal(focused, { userId, language: null, size: DRAW_AHEAD });
  await keepStrokes([...drawableKanji(deal), ...drawSet(deal).map((card) => card.item.id)]);
  for (const room of classrooms) {
    try {
      await fetchCurriculum(room.id);
    } catch (error) {
      // As with a deck: a class deleted a moment ago must not stop the rest.
      if (error instanceof ApiError && error.isNetworkError) throw error;
    }
  }
  const classIds = new Set(classrooms.map((room) => room.id));
  await pruneCurricula(classIds);
  await pruneMyStats(deckIds, classIds);
}

/**
 * Run one sync, in turn (`syncTurns`). In a browser the Web Locks API keeps two
 * tabs from syncing the same account at once (where it is available — it is an
 * optimisation, not a requirement, since replays are harmless).
 */
export const runSync = syncTurns((options: SyncRequest): Promise<SyncReport> => {
  const work = async (): Promise<SyncReport> => {
    const report: SyncReport = {
      pushed: 0,
      pushedWork: false,
      rejected: [],
      pulled: false,
      bambooAwarded: 0,
      chestsAwarded: 0,
      chestsGiven: {},
    };
    try {
      if (options.userId) await push(report);
      if (options.pull === 'ifChanged' ? report.pushedWork : options.pull) {
        await pull(options.userId);
        report.pulled = true;
      }
      await (await localStore()).setMeta(LAST_SYNC_KEY, Date.now());
      return report;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) throw new SyncAuthError();
      throw error;
    }
  };

  const locks = (globalThis as { navigator?: { locks?: LockManagerLike } }).navigator?.locks;
  const store = localStore();
  return (async () => {
    const name = `kantanji-sync-${(await store).name}`;
    return locks ? locks.request(name, work) : work();
  })();
});

type LockManagerLike = {
  request<T>(name: string, callback: () => Promise<T>): Promise<T>;
};

export async function lastSyncedAt(): Promise<number | null> {
  try {
    return await (await localStore()).getMeta<number>(LAST_SYNC_KEY);
  } catch {
    return null;
  }
}
