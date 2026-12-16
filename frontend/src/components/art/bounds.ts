import { pictureBounds } from './pictures';

/** Left, top, right, bottom of a drawing, in its `0 0 100 100` viewBox. */
export type Bounds = readonly [number, number, number, number];

/**
 * Where each drawing actually is inside its square.
 *
 * An item's square is mostly empty: a sparrow fills a third of it, a moss
 * patch a strip along the bottom. Using the whole square as the place to touch
 * made items hard to tell apart and impossible to reach behind one another, so
 * the garden touches each item by these bounds instead.
 *
 * Measured, not guessed: each drawing's `getBBox()` in a browser (the geometry,
 * shadow included; strokes are covered by `STROKE_MARGIN`). **Measure again
 * after changing a drawing**: render the shop and read `svg > g` of each icon.
 * Where an unhappy pose reaches further (the deer drops its head forward, the
 * dragonfly's wings sag), the bounds cover that too.
 * A drawing missing here is touched by its whole square.
 */
const BOUNDS: Record<string, Bounds> = {
  bamboo_shoot: [29, 6, 71, 92],
  bamboo: [6, 3.3, 91.8, 92],
  moss: [9.1, 50.3, 91.2, 91],
  iris: [23, 15, 77, 92],
  pine: [12.7, 16, 86.7, 92],
  maple: [4.8, 11.5, 95.3, 92],
  sakura: [18.4, 8, 83.1, 92],
  pond: [9.8, 20, 90.2, 83.5],
  lotus: [17.3, 25, 79, 79.2],
  waterfall: [10, 13, 90, 92],
  stone: [2, 47, 98, 91],
  lantern: [21, 15.3, 79, 92],
  kadomatsu: [12.5, 15, 88.5, 92],
  torii: [12, 31, 88, 91],
  sparrow: [13, 30.5, 90.2, 90.5],
  frog: [24, 43, 76, 91],
  dragonfly: [10.2, 27.4, 89.8, 88.5],
  koi: [12.5, 38, 88.6, 76.5],
  cat: [26, 26, 79.4, 91],
  dog: [18.7, 11, 82.8, 91],
  deer: [10.9, 5.8, 81.1, 91],
  panda: [15.1, 4.1, 90.5, 91.5],
};

/** An item drawn as an emoji: the glyph, centred, at 62% of the square. */
const EMOJI: Bounds = [19, 19, 81, 81];
const WHOLE: Bounds = [0, 0, 100, 100];

/** Half the widest stroke in any drawing, in viewBox units. */
const STROKE_MARGIN = 2;
/**
 * How far, in pixels, the touch area reaches beyond the drawing on every side.
 * An animal's idle loop moves its touch area along with it (`GardenCanvas`),
 * so this holds for them too.
 */
export const HIT_PADDING = 5;

export function artBounds(plantId: string, hasArtwork: boolean): Bounds {
  // A PNG picture is measured by `npm run garden:images`, and replaces any drawing.
  const picture = pictureBounds(plantId);
  if (picture) return picture;
  if (!hasArtwork) return EMOJI;
  return BOUNDS[plantId] ?? WHOLE;
}

/**
 * The bounds of a drawing turned `degrees` about its foot (50, 86), the way a
 * wilting plant leans (`droopAngle`): the box around the turned corners.
 */
export function leaned(bounds: Bounds, degrees: number): Bounds {
  if (!degrees) return bounds;
  const [x0, y0, x1, y1] = bounds;
  const a = (degrees * Math.PI) / 180;
  const cos = Math.cos(a);
  const sin = Math.sin(a);
  const turned = [
    [x0, y0],
    [x1, y0],
    [x1, y1],
    [x0, y1],
  ].map(([x, y]) => [50 + (x - 50) * cos - (y - 86) * sin, 86 + (x - 50) * sin + (y - 86) * cos]);
  const xs = turned.map(([x]) => x);
  const ys = turned.map(([, y]) => y);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

/**
 * Where an item can be touched, in pixels from the top-left corner of its
 * `size`-pixel square: its drawing (leaned by `degrees`), plus `HIT_PADDING`
 * all round.
 */
export function hitBox(
  plantId: string,
  size: number,
  { degrees = 0, hasArtwork = true }: { degrees?: number; hasArtwork?: boolean } = {},
) {
  const [x0, y0, x1, y1] = leaned(artBounds(plantId, hasArtwork), degrees);
  const unit = size / 100;
  // The SVG clips at its square, so nothing beyond it is drawn to touch.
  const left = Math.max(0, x0 - STROKE_MARGIN) * unit - HIT_PADDING;
  const top = Math.max(0, y0 - STROKE_MARGIN) * unit - HIT_PADDING;
  const right = Math.min(100, x1 + STROKE_MARGIN) * unit + HIT_PADDING;
  const bottom = Math.min(100, y1 + STROKE_MARGIN) * unit + HIT_PADDING;
  return { left, top, width: right - left, height: bottom - top };
}
