import type { CharacterStrokes } from '../lib/strokes';
import * as storage from '../offline/storage';
import { apiRequest } from './client';

/** How each kanji is written, kept for good: it does not change. */
const PREFIX = 'strokes/';
const LICENCE_KEY = 'strokes-licence';
/** As many as the server answers at once. */
const AT_ONCE = 100;
const UNKNOWN: CharacterStrokes = { strokes: [], medians: [] };

/** Fetch, and answer, those of the characters the device does not have; the licence goes with them. */
export async function keepStrokes(characters: readonly string[]): Promise<Record<string, CharacterStrokes>> {
  const fetched: Record<string, CharacterStrokes> = {};
  const store = storage.currentStore();
  const have = new Set((await storage.entries(PREFIX)).map(({ key }) => key.slice(PREFIX.length)));
  const missing = [...new Set(characters)].filter((character) => !have.has(character));
  if (missing.length) await strokesLicence();
  for (let start = 0; start < missing.length; start += AT_ONCE) {
    const batch = missing.slice(start, start + AT_ONCE);
    const answer = await apiRequest<{ characters: Record<string, CharacterStrokes> }>(
      `/strokes?characters=${encodeURIComponent(batch.join(''))}`,
    );
    // One there is no data for is remembered as such, not asked for every time.
    for (const character of batch) {
      fetched[character] = answer.characters[character] ?? UNKNOWN;
      await storage.write(PREFIX + character, fetched[character], null, store);
    }
  }
  return fetched;
}

/** `null` when it is not known how the character is written. */
export async function strokesOf(character: string): Promise<CharacterStrokes | null> {
  const known =
    (await storage.readData<CharacterStrokes>(PREFIX + character)) ?? (await keepStrokes([character]))[character];
  return known?.strokes.length ? known : null;
}

export async function strokesLicence(): Promise<string> {
  const saved = await storage.readData<string>(LICENCE_KEY);
  if (saved) return saved;
  const store = storage.currentStore();
  const { text } = await apiRequest<{ text: string }>('/strokes/licence');
  await storage.write(LICENCE_KEY, text, null, store);
  return text;
}
