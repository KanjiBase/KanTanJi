import type { TranslationKey } from '../i18n';
import type { Rarity } from '../types';

/**
 * A rarity's colour, shown only as the glow around an item as it comes out of
 * a chest — never in the scene, where a garden should look like a garden.
 *
 * Fixed rather than taken from the theme: grey, blue, purple and gold are what
 * players everywhere read as common, rare, epic and legendary.
 */
export const RARITY_COLORS: Record<Rarity, string> = {
  common: '#9CA3AF',
  rare: '#3B82F6',
  epic: '#A855F7',
  legendary: '#F5B301',
};

export const RARITY_KEYS: Record<Rarity, TranslationKey> = {
  common: 'rarity.common',
  rare: 'rarity.rare',
  epic: 'rarity.epic',
  legendary: 'rarity.legendary',
};
