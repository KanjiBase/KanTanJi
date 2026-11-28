import * as Font from 'expo-font';
import { useEffect, useState } from 'react';
import { Platform } from 'react-native';

import { CARD_FONTS } from '../config/cardFonts';
import { RARITIES, type Rarity } from '../types';

/**
 * Loads the card fonts set in `config/cardFonts.ts`, each the first time a
 * card of its rarity is about to be drawn, never at start-up: a Japanese font
 * is a few megabytes, and most screens show no cards.
 */

const familyOf = (rarity: Rarity) => `KantanjiCard-${rarity}`;

/** The rarities whose font has loaded. */
const ready = new Set<Rarity>();
/** One load per rarity: a font that failed is not tried again on every card. */
const loads = new Map<Rarity, Promise<boolean>>();

/** Starts loading a rarity's font, once. Resolves to whether it can be used. */
function load(rarity: Rarity): Promise<boolean> {
  const source = CARD_FONTS[rarity];
  if (source === undefined) return Promise.resolve(false);
  let pending = loads.get(rarity);
  if (!pending) {
    pending = Font.loadAsync(familyOf(rarity), source).then(
      () => {
        ready.add(rarity);
        return true;
      },
      (error: unknown) => {
        console.warn(`The ${rarity} card font did not load; those cards keep the usual font.`, error);
        return false;
      },
    );
    loads.set(rarity, pending);
  }
  return pending;
}

/** Starts loading every card font, for a screen about to show cards (a chest about to be opened). */
export function preloadCardFonts(): void {
  void Promise.all(RARITIES.map(load)).then(wakeWebFonts);
}

/**
 * On the web, expo-font adds each font's `@font-face` rule to one shared style
 * element. Every rule added makes the browser read the whole sheet again and
 * forget the fonts that sheet had already loaded. Their files stay in the
 * browser's cache, but each font would only be loaded again when a card first
 * used it, with the kanji invisible meanwhile: in a chest, as the card is
 * revealed. Once every rule is in, this has the browser load them all again,
 * from its cache.
 */
function wakeWebFonts(): void {
  if (Platform.OS !== 'web' || typeof document === 'undefined' || !document.fonts) return;
  for (const rarity of ready) {
    void document.fonts.load(`1em "${familyOf(rarity)}"`).catch(() => undefined);
  }
}

/**
 * The `fontFamily` for a card's kanji: its rarity's font once loaded,
 * `undefined` (the usual font) until then, or if the rarity has none.
 */
export function useCardFont(rarity: Rarity | null): string | undefined {
  const wanted = rarity !== null && CARD_FONTS[rarity] !== undefined;
  // Bumped when the font arrives, so the card draws again with it.
  const [, setLoaded] = useState(0);
  useEffect(() => {
    if (!wanted || ready.has(rarity)) return undefined;
    let live = true;
    void load(rarity).then((ok) => {
      if (ok && live) setLoaded((count) => count + 1);
    });
    return () => {
      live = false;
    };
  }, [rarity, wanted]);
  return wanted && ready.has(rarity) ? familyOf(rarity) : undefined;
}
