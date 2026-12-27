import type { FontSource } from 'expo-font';

import type { Rarity } from '../types';

/**
 * The font each card rarity draws its kanji in: the one place to change it.
 *
 * To try a font, put its .ttf or .otf file in `frontend/assets/fonts/` and
 * point a rarity at it here, then rebuild. A rarity that is left out (or
 * commented out) keeps the app's usual font. So does a card whose font is
 * still loading or failed to load, and a card not collected yet, which has no
 * rarity. Only the kanji on the card changes; the caption under it keeps the
 * app's font.
 *
 * The kanji is drawn in the font's own weight, with no bold added, so a font
 * looks as it was designed. The web app keeps each font file for offline use
 * only up to 5 MB (`workbox-config.js`). A bigger file still works, but only
 * online.
 */
export const CARD_FONTS: Partial<Record<Rarity, FontSource>> = {
  rare: require('../../assets/fonts/Naganoshi.ttf'),
  epic: require('../../assets/fonts/mofuji04.ttf'),
  // A semi-cursive brush hand: the hardest to read, so only on the rarest cards.
  legendary: require('../../assets/fonts/ShokakiSarariGyotai.ttf'),
};
