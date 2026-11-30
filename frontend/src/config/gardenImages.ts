/**
 * Garden items drawn from PNG files: how each one stands and moves.
 *
 * To add one:
 *
 * 1. Put its picture in `frontend/assets/garden/`, named after the item's id
 *    in `data/plants.json`: `paper_lantern.png`, on a transparent background.
 *    Margins do not matter: the item is placed by its visible pixels, centred,
 *    as big as fits, standing on its lowest one. Optionally add
 *    `paper_lantern.unhappy.png`, shown while the garden is neglected.
 * 2. Run `npm run garden:images` in `frontend/`. It registers the file and
 *    measures where the picture's visible pixels are, so the item is touched
 *    by them rather than by its whole square.
 * 3. Add the item to `data/plants.json` (name, price, rarity, an emoji for
 *    anywhere it cannot be drawn) and rebuild.
 *
 * A picture behaves like a drawn item in every way: it fades and leans when
 * the garden is neglected, gets a soft shadow, and can be moved, resized and
 * stacked. A picture with the id of a drawn item replaces the drawing.
 *
 * An item needs an entry here only to change the defaults below.
 */
export type GardenImageOptions = {
  /**
   * Where the item touches the ground, as a fraction of the picture's height
   * from its top. By default its lowest visible pixel; set it for a picture
   * with something visible below the feet (a reflection, a pool).
   */
  foot?: number;
  /**
   * How much of its square the picture fills, 0–1. 1, the default, makes it
   * as big as fits; a frog might be 0.5. The square itself grows and shrinks
   * with the item's size in the garden, as a drawing's does.
   */
  size?: number;
  /** A soft shadow under it, as the drawn items have. On by default; off for water or anything flat. */
  shadow?: boolean;
  /** An animal's idle loop, as the drawn animals have: a hop, a sway, a hover or a swim. */
  motion?: 'hop' | 'sway' | 'hover' | 'swim';
};

export const GARDEN_IMAGE_OPTIONS: Record<string, GardenImageOptions> = {
  // paper_lantern: { size: 0.8 },
  // tanuki: { motion: 'sway' },
};
