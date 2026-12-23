import type { Assignment, Classroom, Curriculum, DeckDetail, DeckMeta, GardenRules, GardenState, Plant, TestForStudent } from '../types';
import { upgradedHomework } from '../lib/homework';
import { upgraded } from '../lib/curriculum';
import * as storage from './storage';

/**
 * The cache keys, and the read side of what is available offline.
 *
 * Decks are no longer saved one by one: every sync downloads every deck in your
 * list (see `sync.ts`), so "downloaded" simply means "there is a copy here".
 * The write side lives in the API modules, which write each response through
 * as it arrives, so a screen that loaded something once can show it again
 * without a connection.
 */

export const DECK_LIST_KEY = 'decks/list';
const DECK_PREFIX = 'decks/detail/';
export const GARDEN_KEY = 'garden/state';
export const SHOP_KEY = 'garden/shop';
export const CHESTS_KEY = 'garden/chests';
export const CARDS_KEY = 'cards/collection';
export const SCHEDULE_KEY = 'schedule';
export const CLASSES_KEY = 'classes/list';
const CURRICULUM_PREFIX = 'classes/curriculum/';
export const HOMEWORK_KEY = 'homework/assignments';
export const TESTS_KEY = 'homework/tests';
const MY_STATS_PREFIX = 'stats/me/';
/** The deck part of a *My progress* key when the view covers every deck. */
const ALL_DECKS = '*';
/** And when it covers what one class studies: this, then the class's id. */
const CLASS = 'class:';

export function deckKey(deckId: string): string {
  return `${DECK_PREFIX}${deckId}`;
}

export function curriculumKey(classroomId: string): string {
  return `${CURRICULUM_PREFIX}${classroomId}`;
}

/** Drop the curricula of classes that are no longer yours. */
export async function pruneCurricula(keep: Set<string>): Promise<void> {
  for (const { key } of await storage.entries(CURRICULUM_PREFIX)) {
    if (!keep.has(key.slice(CURRICULUM_PREFIX.length))) await storage.remove(key);
  }
}

/** One view of *My progress*: a period (0 = all time), across everything, within a deck or a class. */
export function myStatsKey(
  days: number,
  { deckId, classroomId }: { deckId?: string | null; classroomId?: string | null } = {},
): string {
  return `${MY_STATS_PREFIX}${days}/${deckId || (classroomId ? `${CLASS}${classroomId}` : ALL_DECKS)}`;
}

/** Drop the saved *My progress* views of decks and classes that are no longer yours. */
export async function pruneMyStats(keepDecks: Set<string>, keepClasses: Set<string>): Promise<void> {
  for (const { key } of await storage.entries(MY_STATS_PREFIX)) {
    const view = key.slice(MY_STATS_PREFIX.length);
    const of = view.slice(view.indexOf('/') + 1);
    const kept = of.startsWith(CLASS) ? keepClasses.has(of.slice(CLASS.length)) : of === ALL_DECKS || keepDecks.has(of);
    if (!kept) await storage.remove(key);
  }
}

export type Shop = { plants: Plant[]; rules: GardenRules | null };

export type SavedDeck = {
  id: string;
  title: string;
  titles?: Record<string, string>;
  savedAt: number;
  /** Approximate bytes on disk. */
  bytes: number;
};

export async function getOfflineDeck(deckId: string): Promise<DeckDetail | null> {
  return storage.readData<DeckDetail>(deckKey(deckId));
}

/** Ids of every deck with a copy on this device. */
export async function downloadedDeckIds(): Promise<Set<string>> {
  const rows = await storage.entries(DECK_PREFIX);
  return new Set(rows.map((row) => row.key.slice(DECK_PREFIX.length)));
}

/** The downloaded decks, with age and size, for the Settings screen. */
export async function listSavedDecks(): Promise<SavedDeck[]> {
  const rows = await storage.entries(DECK_PREFIX);
  const listed = new Map((await cachedDeckList())?.map((deck) => [deck.id, deck]) ?? []);
  const decks: SavedDeck[] = [];
  for (const row of rows) {
    const id = row.key.slice(DECK_PREFIX.length);
    const deck = listed.get(id) ?? (await getOfflineDeck(id));
    decks.push({ id, title: deck?.title ?? id, titles: deck?.titles, savedAt: row.savedAt, bytes: row.bytes });
  }
  return decks.sort((a, b) => a.title.localeCompare(b.title));
}

/** Drop the copies of decks that are no longer in your list. */
export async function pruneDecks(keep: Set<string>): Promise<void> {
  for (const id of await downloadedDeckIds()) {
    if (!keep.has(id)) await storage.remove(deckKey(id));
  }
}

/** Every deck usable offline right now. Used to build the reader's dictionary. */
export async function offlineDecks(): Promise<DeckDetail[]> {
  const ids = [...(await downloadedDeckIds())];
  const decks = await Promise.all(ids.map((id) => getOfflineDeck(id)));
  return decks.filter((deck): deck is DeckDetail => deck !== null);
}

/** The last deck list we saw, so the deck page is not empty offline. */
export async function cachedDeckList(): Promise<DeckMeta[] | null> {
  return storage.readData<DeckMeta[]>(DECK_LIST_KEY);
}

export async function cachedGarden(): Promise<GardenState | null> {
  return storage.readData<GardenState>(GARDEN_KEY);
}

export async function cachedShop(): Promise<Shop | null> {
  return storage.readData<Shop>(SHOP_KEY);
}

export async function cachedClassrooms(): Promise<Classroom[] | null> {
  return storage.readData<Classroom[]>(CLASSES_KEY);
}

export async function cachedCurriculum(classroomId: string): Promise<Curriculum | null> {
  const kept = await storage.readData<Curriculum>(curriculumKey(classroomId));
  return kept && upgraded(kept);
}

export async function cachedAssignments(): Promise<Assignment[] | null> {
  return (await storage.readData<Assignment[]>(HOMEWORK_KEY))?.map(upgradedHomework) ?? null;
}

export async function cachedTests(): Promise<TestForStudent[] | null> {
  return storage.readData<TestForStudent[]>(TESTS_KEY);
}
