import React from 'react';
import { Image as SvgImage } from 'react-native-svg';

import { GARDEN_IMAGE_OPTIONS, type GardenImageOptions } from '../../config/gardenImages';
import type { Bounds } from './bounds';
import { PICTURES } from './pictures.generated';
import { GROUND, GroundShadow } from './shared';

/** One PNG, as `scripts/garden-images.mjs` measured it. */
export type Picture = {
  /** A bundled image (`require`). */
  source: number;
  width: number;
  height: number;
  /** The box round its visible pixels: left, top, right, bottom, in pixels. */
  opaque: readonly [number, number, number, number];
};
export type GardenPictures = Record<string, Picture & { unhappy?: Picture }>;

/**
 * Garden items drawn from PNG files rather than vector drawings.
 *
 * A picture is drawn **inside the same SVG** as a drawing (`index.tsx`), as an
 * SVG image in the `0 0 100 100` square. That one choice gives it everything a
 * drawing has, on the web and in the apps alike: the colour drains out of it
 * and it leans when the garden is neglected (the filter and the turn are on
 * the group round it), an animal idles, and the scene moves, sizes and stacks
 * it as it does any item. Only the touch box needs to know it is a picture.
 *
 * Which files there are, their sizes and where their visible pixels are come
 * from `pictures.generated.ts` (`npm run garden:images`); how each one stands
 * and moves from `config/gardenImages.ts`.
 */

const NONE: GardenImageOptions = {};

function optionsOf(plantId: string): GardenImageOptions {
  return GARDEN_IMAGE_OPTIONS[plantId] ?? NONE;
}

const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

/**
 * Where a picture goes in its square, in viewBox units.
 *
 * Placed by its **visible** pixels, so transparent margins round it change
 * nothing: the visible part is centred, as big as fits (times `size`), with
 * its foot on the ground line at 86, where every drawing stands. A picture
 * and a drawing dropped at the same point stand on the same spot. The foot is
 * the lowest visible pixel unless `foot` says otherwise; what is visible
 * below it may use the strip under the ground line.
 */
function placement(picture: Picture, options: GardenImageOptions) {
  const [left, top, right, bottom] = picture.opaque;
  const footRow =
    options.foot === undefined ? bottom : clamp(options.foot, 0, 1) * picture.height;
  const above = Math.max(1, footRow - top);
  const below = Math.max(0, bottom - footRow);
  let scale = Math.min(100 / Math.max(1, right - left), GROUND / above);
  if (below > 0) scale = Math.min(scale, (100 - GROUND) / below);
  scale *= clamp(options.size ?? 1, 0.05, 1);
  const x = 50 - ((left + right) / 2) * scale;
  const y = GROUND - footRow * scale;
  const visible: Bounds = [x + left * scale, y + top * scale, x + right * scale, y + bottom * scale];
  return { x, y, width: picture.width * scale, height: picture.height * scale, visible };
}

/** The contact shadow under what is visible, as `GroundShadow` draws it. */
function shadowOf(visible: Bounds) {
  const cx = (visible[0] + visible[2]) / 2;
  const rx = Math.max(4, (visible[2] - visible[0]) * 0.4);
  const ry = 4;
  return { cx, rx, ry, box: [cx - rx, GROUND + 1 - ry, cx + rx, GROUND + 1 + ry] as Bounds };
}

export function hasPicture(plantId: string): boolean {
  return plantId in PICTURES;
}

/** A picture's idle loop, from its options. */
export function pictureMotion(plantId: string) {
  return optionsOf(plantId).motion ?? null;
}

/**
 * Where a picture is visible, shadow included, in viewBox units: what its
 * touch box is built round (`bounds.ts`). Its unhappy picture counts as well,
 * so the box fits whichever is shown. `null` for an item with no picture.
 */
export function pictureBounds(plantId: string): Bounds | null {
  const picture = PICTURES[plantId];
  if (!picture) return null;
  const options = optionsOf(plantId);
  const boxes = [picture, picture.unhappy]
    .filter((p): p is Picture => Boolean(p))
    .flatMap((p) => {
      const { visible } = placement(p, options);
      return options.shadow === false ? [visible] : [visible, shadowOf(visible).box];
    });
  return [
    Math.min(...boxes.map((b) => b[0])),
    Math.min(...boxes.map((b) => b[1])),
    Math.max(...boxes.map((b) => b[2])),
    Math.max(...boxes.map((b) => b[3])),
  ];
}

/** The picture of an item, for the inside of `PlantArt`'s SVG. */
export function PictureArt({ plantId, unhappy = false }: { plantId: string; unhappy?: boolean }) {
  const picture = PICTURES[plantId];
  if (!picture) return null;
  const options = optionsOf(plantId);
  const shown = unhappy && picture.unhappy ? picture.unhappy : picture;
  const { x, y, width, height, visible } = placement(shown, options);
  const shadow = options.shadow === false ? null : shadowOf(visible);
  return (
    <>
      {shadow ? <GroundShadow cx={shadow.cx} rx={shadow.rx} ry={shadow.ry} /> : null}
      <SvgImage href={shown.source} x={x} y={y} width={width} height={height} preserveAspectRatio="none" />
    </>
  );
}
