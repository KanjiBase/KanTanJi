import React from 'react';
import { Ellipse, Path } from 'react-native-svg';

/**
 * Shared palette and building blocks for the garden illustrations.
 *
 * Every drawing uses a `0 0 100 100` viewBox with the ground line at y = 86, so
 * a pine and a stone lantern standing on neighbouring tiles sit on the same
 * horizon. Water pieces ignore the ground line and fill their tile instead.
 *
 * These colours deliberately do **not** come from the app's theme. A garden is a
 * literal picture of soil, leaves and vermilion paint; recolouring the earth to
 * match an indigo UI accent would look wrong. The surrounding chrome — cards,
 * text, buttons — stays theme-driven as everywhere else.
 */

export const GROUND = 86;

/**
 * How a neglected garden is drawn: the colour drains out of it.
 *
 * This is one SVG colour-matrix filter applied over a whole drawing, rather
 * than a second "wilted" palette threaded through all eighteen of them. That
 * matters more than it sounds: a parallel palette would be eighteen drawings to
 * keep in step every time one is tweaked, and the first thing to rot would be
 * the ones nobody looks at.
 *
 * The matrix is the standard saturation matrix with a warm offset added, so the
 * colour does not just go grey — it goes dry and brown, the way a garden
 * actually looks when it has been left. `health` is the 0–1 figure the server
 * derives from practice history; 1 means no filter at all.
 */
export function drainMatrix(health: number): string {
  // Non-linear on purpose. A straight `0.25 + 0.75 * health` was the first
  // attempt and the difference between a thriving garden and a neglected one
  // was almost invisible — which defeats the entire point of the mechanic.
  // The curve keeps "slightly behind" gentle and makes "left for a week" stark.
  const s = Math.pow(Math.max(0, Math.min(1, health)), 1.6);
  const drain = 1 - s;
  // Light drains out of it too: faded alone reads as a washed-out photo,
  // whereas faded *and* darker reads as something that needs water.
  const dim = 1 - 0.22 * drain;

  // Written out rather than generated: a colour matrix is easier to check by
  // eye in the shape it is actually sent in.
  const rr = (0.213 + 0.787 * s) * dim;
  const rg = (0.715 - 0.715 * s) * dim;
  const rb = (0.072 - 0.072 * s) * dim;
  const gr = (0.213 - 0.213 * s) * dim;
  const gg = (0.715 + 0.285 * s) * dim;
  const gb = (0.072 - 0.072 * s) * dim;
  const br = (0.213 - 0.213 * s) * dim;
  const bg = (0.715 - 0.715 * s) * dim;
  const bb = (0.072 + 0.928 * s) * dim;

  // The warm shift, strongest when the most colour has gone. This is what turns
  // grey into dry straw, and it is the difference between a garden that looks
  // broken and one that looks thirsty.
  const warmR = 0.16 * drain;
  const warmG = 0.09 * drain;
  const warmB = -0.05 * drain;

  return [
    rr, rg, rb, 0, warmR,
    gr, gg, gb, 0, warmG,
    br, bg, bb, 0, warmB,
    0, 0, 0, 1, 0,
  ]
    .map((value) => value.toFixed(4))
    .join(' ');
}

/**
 * How far a wilting plant leans, in degrees, about its base.
 *
 * Same curve as the colour drain, so the lean and the fading arrive together.
 * At 12° a neglected tree is unmistakably sagging without looking blown over.
 */
export function droopAngle(health: number, lean: number): number {
  const drain = 1 - Math.pow(Math.max(0, Math.min(1, health)), 1.6);
  return drain * 12 * lean;
}

export const ART = {
  // Foliage, from the deep shadow side to the lit side.
  leafDeep: '#245b32',
  leafDark: '#2f6b3a',
  leaf: '#3f8c4a',
  leafLight: '#5fa85f',
  mossDark: '#4a7638',
  moss: '#6a9c4a',
  mossLight: '#8dba63',

  // Wood, straw and earth.
  trunkDark: '#43301f',
  trunk: '#6b4a33',
  trunkLight: '#8a6344',
  straw: '#c9a267',
  strawDark: '#a37f49',
  bambooPale: '#e3d6a8',
  bambooCut: '#f2ead0',
  bambooGreen: '#86a95c',

  // Blossom.
  sakura: '#f2aec9',
  sakuraDeep: '#dd81a8',
  sakuraPale: '#fcdde9',

  // Autumn maple.
  mapleRed: '#d1452e',
  mapleDeep: '#a52d1f',
  mapleOrange: '#e8833a',

  // Water.
  water: '#4b9ec4',
  waterDeep: '#2d7aa2',
  waterPale: '#a2d8ea',

  // Iris and lotus.
  iris: '#7a63c4',
  irisDeep: '#53409b',
  irisSignal: '#f0c64c',
  lotus: '#f293b2',
  lotusDeep: '#dd6d95',

  // Stone.
  stone: '#9aa1a5',
  stoneDark: '#737a7f',
  stoneDeep: '#5c6267',
  stoneLight: '#bcc2c5',
  gravel: '#cfd2d0',

  // Paint and light.
  vermilion: '#d64428',
  vermilionDark: '#a7301b',
  vermilionLight: '#e8674a',
  glow: '#ffd98a',
  glowWarm: '#f7b749',
  white: '#fbfaf6',
  shadow: '#000000',
} as const;

/**
 * The soft contact shadow under anything standing on soil.
 *
 * Without it the illustrations look pasted on rather than planted. Drawn first
 * in every piece so the plant itself paints over the top of it.
 */
export function GroundShadow({
  cx = 50,
  rx = 24,
  ry = 5,
  opacity = 0.16,
}: {
  cx?: number;
  rx?: number;
  ry?: number;
  opacity?: number;
}) {
  return (
    <Ellipse cx={cx} cy={GROUND + 1} rx={rx} ry={ry} fill={ART.shadow} opacity={opacity} />
  );
}

/** A small mound of turned earth, for things that are pushing up out of it. */
export function Mound({ cx = 50, rx = 20 }: { cx?: number; rx?: number }) {
  return (
    <Path
      d={`M${cx - rx} ${GROUND} Q${cx - rx * 0.5} ${GROUND - 8} ${cx} ${GROUND - 8} Q${cx + rx * 0.5} ${GROUND - 8} ${cx + rx} ${GROUND} Z`}
      fill={ART.trunk}
      opacity={0.5}
    />
  );
}

/**
 * One five-petal blossom, used to fleck the cherry and maple canopies.
 *
 * Petals are placed by angle rather than written out as a path so the same
 * component can be any size anywhere in the drawing.
 */
export function Blossom({
  cx,
  cy,
  r = 4,
  fill = ART.sakuraPale,
  centre = ART.glowWarm,
}: {
  cx: number;
  cy: number;
  r?: number;
  fill?: string;
  centre?: string;
}) {
  const petals = [0, 72, 144, 216, 288].map((degrees) => {
    const radians = (degrees * Math.PI) / 180;
    return {
      x: cx + Math.cos(radians) * r * 0.62,
      y: cy + Math.sin(radians) * r * 0.62,
    };
  });

  return (
    <>
      {petals.map((petal, index) => (
        <Ellipse key={index} cx={petal.x} cy={petal.y} rx={r * 0.52} ry={r * 0.52} fill={fill} />
      ))}
      <Ellipse cx={cx} cy={cy} rx={r * 0.24} ry={r * 0.24} fill={centre} />
    </>
  );
}
