import type { LocalStore } from './store/types';

/**
 * Starred words and kanji in one account's local store, and their place in its
 * queue. One operation per star, so stars given on two devices offline are
 * both kept.
 *
 * Every function takes the store, so the rules can be checked without a
 * device (`scripts/check-focus.mts`); the app goes through `favourites.ts`.
 */

export const FAVOURITE_OP = 'favourite.set';

/** `starred` false: the star was taken off, which a late older change must not undo. */
export type Favourite = { item: string; starred: boolean; changed_at: string };

/** Kept beside the cache rather than in it: a guest's are nowhere else. */
const META_KEY = 'favourites';

export async function readFavourites(store: LocalStore): Promise<Favourite[]> {
  return (await store.getMeta<Favourite[]>(META_KEY)) ?? [];
}

/** The items with a star, the latest first. */
export function starredItems(favourites: Favourite[]): string[] {
  return favourites
    .filter((one) => one.starred)
    .sort((a, b) => Date.parse(b.changed_at) - Date.parse(a.changed_at))
    .map((one) => one.item);
}

const without = (favourites: Favourite[], items: ReadonlySet<string>) => favourites.filter((one) => !items.has(one.item));

/**
 * Star an item or take its star off, and queue that for the account's other
 * devices when `opId` is given (a guest has none). Only the last change of an
 * item matters, so it takes the place of one still waiting.
 */
export async function storeFavourite(store: LocalStore, favourite: Favourite, opId: string | null): Promise<Favourite[]> {
  const next = [...without(await readFavourites(store), new Set([favourite.item])), favourite];
  await store.setMeta(META_KEY, next);
  if (opId === null) return next;
  const overtaken = (await store.listOutbox()).filter((op) => op.kind === FAVOURITE_OP && op.item === favourite.item);
  await store.addOutbox({ op_id: opId, kind: FAVOURITE_OP, created_at: favourite.changed_at, ...favourite });
  if (overtaken.length > 0) await store.removeOutbox(overtaken.map((op) => op.op_id));
  return next;
}

/** Take over what the server has, except for items with a change still waiting here. */
export async function takeFavourites(store: LocalStore, pulled: Favourite[]): Promise<Favourite[]> {
  const waiting = new Set((await store.listOutbox()).filter((op) => op.kind === FAVOURITE_OP).map((op) => String(op.item)));
  const own = (await readFavourites(store)).filter((one) => waiting.has(one.item));
  const next = [...without(pulled, waiting), ...own];
  await store.setMeta(META_KEY, next);
  return next;
}
