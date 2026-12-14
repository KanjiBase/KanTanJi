import React from 'react';
import { Circle, Ellipse, G, Path } from 'react-native-svg';

import { ART, BambooLeaf, Blossom, Culm, GROUND, GroundShadow, Mound } from './shared';

/**
 * The planting category: things that grow out of the soil.
 *
 * Each export is a fragment of SVG primitives, not a whole `<Svg>` — the
 * wrapper lives in `index.tsx` so the viewBox and sizing are decided in exactly
 * one place.
 *
 * House style, so every drawing looks like part of one set:
 *   - flat colour, no strokes except where a line *is* the subject
 *   - three tones per material: a shadow side, a body, and one highlight
 *   - the shadow layer is drawn first and offset a few units, which reads as
 *     depth without anyone having to compute a gradient
 */

/** 竹の子 — a bamboo shoot pushing up through turned earth. */
export function BambooShoot() {
  return (
    <>
      <GroundShadow rx={20} />
      <Mound rx={21} />

      {/* The shoot is a cone of overlapping sheaths. */}
      <Path d={`M33 ${GROUND} Q34 54 50 20 Q66 54 67 ${GROUND} Z`} fill={ART.bambooPale} />
      <Path d={`M50 20 Q66 54 67 ${GROUND} L50 ${GROUND} Z`} fill={ART.strawDark} opacity={0.32} />

      {/* Each sheath wraps over the one below it, so the edges are bands with a
          shadow under them rather than hairlines — that overlap is what makes a
          takenoko look layered instead of like a smooth cone. */}
      <Path d="M34 74 Q50 84 66 74 L66 78 Q50 88 34 78 Z" fill={ART.strawDark} opacity={0.5} />
      <Path d="M37 61 Q50 70 63 61 L63 65 Q50 74 37 65 Z" fill={ART.strawDark} opacity={0.45} />
      <Path d="M41 48 Q50 56 59 48 L59 52 Q50 60 41 52 Z" fill={ART.strawDark} opacity={0.4} />
      <Path d="M44 37 Q50 43 56 37 L56 40 Q50 46 44 40 Z" fill={ART.strawDark} opacity={0.35} />

      {/* The brown mottling every bamboo sheath has. */}
      <Ellipse cx={43} cy={68} rx={2.2} ry={1.4} fill={ART.trunk} opacity={0.4} />
      <Ellipse cx={57} cy={56} rx={1.8} ry={1.2} fill={ART.trunk} opacity={0.35} />
      <Ellipse cx={46} cy={44} rx={1.5} ry={1} fill={ART.trunk} opacity={0.3} />

      {/* Leaf tips just breaking out of the top. */}
      <Path d="M50 24 Q41 11 34 16 Q41 23 50 24 Z" fill={ART.bambooGreen} />
      <Path d="M50 24 Q59 9 67 14 Q58 22 50 24 Z" fill={ART.leaf} />
      <Path d="M50 23 Q52 12 50 6 Q47 13 50 23 Z" fill={ART.leafDark} />
    </>
  );
}

/** A spray of leaves where a twig ends: each leaf `[angle, length, fill]`. */
function LeafSpray({ x, y, leaves }: { x: number; y: number; leaves: [number, number, string][] }) {
  return (
    <>
      {leaves.map(([angle, length, fill], index) => (
        <BambooLeaf key={index} x={x} y={y} angle={angle} length={length} width={length * 0.2} fill={fill} />
      ))}
    </>
  );
}

/** 竹 — bamboo, grown: three culms and their sprays of narrow leaves. What the shoot becomes. */
export function Bamboo() {
  return (
    <>
      <GroundShadow rx={24} />

      {/* Back culms first, darker, so the front one stands out against them. */}
      <Culm x0={34} x1={30} top={22} width={5.4} nodes={[0.18, 0.4, 0.62, 0.84]} body={ART.culmDark} shade={ART.leafDeep} />
      <Culm x0={63} x1={67} top={30} width={5} nodes={[0.22, 0.46, 0.7, 0.9]} body={ART.culmDark} shade={ART.leafDeep} />

      {/* Twigs out to the side sprays. */}
      <Path d="M32.5 50 Q26 46 21 47" stroke={ART.culmDark} strokeWidth={1.2} strokeLinecap="round" fill="none" />
      <Path d="M65 57 Q71 52 77 52" stroke={ART.culmDark} strokeWidth={1.2} strokeLinecap="round" fill="none" />
      <Path d="M50.5 43 Q57 37 63 37" stroke={ART.culm} strokeWidth={1.3} strokeLinecap="round" fill="none" />

      <LeafSpray x={30} y={24} leaves={[[-128, 15, ART.leafDark], [-162, 17, ART.leaf], [168, 14, ART.leafDark], [-100, 12, ART.leaf]]} />
      <LeafSpray x={67} y={32} leaves={[[-52, 15, ART.leafDark], [-12, 17, ART.leaf], [22, 14, ART.leafDark]]} />
      <LeafSpray x={21} y={47} leaves={[[-170, 15, ART.leaf], [158, 14, ART.leafDark], [-140, 11, ART.leafLight]]} />
      <LeafSpray x={77} y={52} leaves={[[-18, 14, ART.leaf], [16, 15, ART.leafDark], [42, 11, ART.leaf]]} />

      <Culm x0={48} x1={51} top={15} width={7} nodes={[0.15, 0.34, 0.53, 0.72, 0.89]} />

      <LeafSpray x={63} y={37} leaves={[[-28, 14, ART.leafLight], [8, 15, ART.leaf], [36, 12, ART.leafDark]]} />
      <LeafSpray x={51} y={17} leaves={[[-70, 13, ART.leafLight], [-118, 15, ART.leaf], [-24, 15, ART.leafDark], [-150, 12, ART.leafDark]]} />

      {/* A shoot coming up beside them, so the grove is still growing. */}
      <Path d={`M71 ${GROUND} Q72 78 75 72 Q78 78 79 ${GROUND} Z`} fill={ART.bambooPale} />
      <Path d={`M75 72 Q78 78 79 ${GROUND} L75 ${GROUND} Z`} fill={ART.strawDark} opacity={0.35} />
      <Path d="M75 73 Q73 68 71 69 Q73 71 75 73 Z" fill={ART.bambooGreen} />
    </>
  );
}

/**
 * The outline of a cushion of moss: the top half of an ellipse standing at
 * `base`, its rim broken into `tufts` small bumps of uneven height. `belly`
 * rounds the bottom edge down by that much instead of cutting it straight,
 * for the layers that sit on another cushion rather than on the soil.
 *
 * A smooth dome reads as a hill or a green pillow, which is what the first
 * moss was. A rim of tufts is what reads as a mat of tiny shoots.
 */
function cushion(cx: number, rx: number, ry: number, tufts: number, base = GROUND, belly = 0): string {
  const at = (a: number) => [cx + rx * Math.cos(a), base - ry * Math.sin(a)];
  let d = `M${(cx - rx).toFixed(1)} ${base}`;
  for (let i = 0; i < tufts; i++) {
    const a1 = Math.PI * (1 - (i + 1) / tufts);
    const am = Math.PI * (1 - (i + 0.5) / tufts);
    const [x1, y1] = at(a1);
    const [xm, ym] = at(am);
    // Push the control point out along the ellipse's normal. Three heights in
    // turn, so the tufts do not look stamped.
    const nx = Math.cos(am) * ry;
    const ny = -Math.sin(am) * rx;
    const push = (2.6 + (i % 3) * 0.9) / Math.hypot(nx, ny);
    d += ` Q${(xm + nx * push).toFixed(1)} ${(ym + ny * push).toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  if (belly) d += ` Q${cx.toFixed(1)} ${(base + belly * 2).toFixed(1)} ${(cx - rx).toFixed(1)} ${base}`;
  return `${d} Z`;
}

/** The three cushions of the moss patch, back to front: `[cx, rx, ry, tufts]`. */
const MOSS_CUSHIONS: [number, number, number, number][] = [
  [30, 20, 19, 9],
  [70, 20, 17, 8],
  [50, 22, 26, 11],
];

/**
 * One moss sporophyte: a thin red-brown stalk with its capsule nodding at the
 * top. Upright capsules read as bulrushes; it is the nod that says moss.
 */
function Sporophyte({ x, y, height, lean }: { x: number; y: number; height: number; lean: number }) {
  const tx = x + lean;
  const ty = y - height;
  const side = lean < 0 ? -1 : 1;
  return (
    <>
      <Path
        d={`M${x} ${y} Q${x + lean * 0.2} ${y - height * 0.7} ${tx} ${ty}`}
        stroke={ART.chestnutLight}
        strokeWidth={0.6}
        strokeLinecap="round"
        fill="none"
      />
      <Ellipse
        cx={tx + side * 1.1}
        cy={ty + 0.2}
        rx={1.5}
        ry={0.75}
        fill={ART.chestnut}
        transform={`rotate(${side * 35}, ${tx}, ${ty})`}
      />
    </>
  );
}

/**
 * 苔 — a moss patch: low, soft, and the only piece with no vertical line.
 *
 * Three overlapping cushions, each in three tones (the shaded rim, the body,
 * a lit crown up and to the left), with a few sporophytes standing out of
 * them. Real moss sporophytes are fine red-brown hairs; the first drawing's
 * thick pale-green stalks read as antennae.
 */
export function MossPatch() {
  return (
    <>
      <GroundShadow rx={40} ry={4} opacity={0.14} />

      {/* The shadow layer: every cushion at full size. */}
      {MOSS_CUSHIONS.map(([cx, rx, ry, tufts]) => (
        <Path key={`s${cx}`} d={cushion(cx, rx, ry, tufts)} fill={ART.mossDark} />
      ))}
      {/* The body, a little smaller and shifted up and left, so a shaded rim
          stays showing down the right. Its bottom is rounded rather than cut
          straight, so the shade between cushions reads as crevices, not as
          the edge of a planter. */}
      {MOSS_CUSHIONS.map(([cx, rx, ry, tufts]) => (
        <Path key={`b${cx}`} d={cushion(cx - 1.5, rx - 2.5, ry - 2.5, tufts, GROUND - 3.5, 3)} fill={ART.moss} />
      ))}
      {/* Lit crowns, up and to the left of each cushion. */}
      {MOSS_CUSHIONS.map(([cx, rx, ry]) => (
        <Path
          key={`l${cx}`}
          d={cushion(cx - rx * 0.25, rx * 0.5, ry * 0.36, 6, GROUND - ry * 0.55, ry * 0.12)}
          fill={ART.mossLight}
          opacity={0.7}
        />
      ))}

      {/* Texture: flecks of light on the shoots, a few dark hollows. */}
      {[
        [21, 75], [24, 71.5], [41, 76], [44, 79.5], [57, 74.5], [61, 71], [74, 77], [77, 73.5], [33, 79], [66, 80],
      ].map(([x, y]) => (
        <Circle key={`f${x}`} cx={x} cy={y} r={0.8} fill={ART.mossLight} opacity={0.8} />
      ))}
      <Circle cx={36} cy={72} r={1.1} fill={ART.mossDark} opacity={0.6} />
      <Circle cx={60} cy={79} r={1.2} fill={ART.mossDark} opacity={0.6} />
      <Circle cx={80} cy={70} r={1} fill={ART.mossDark} opacity={0.6} />
      <Circle cx={52} cy={70} r={1} fill={ART.mossDark} opacity={0.5} />

      <Sporophyte x={33} y={68} height={9} lean={-1.5} />
      <Sporophyte x={46} y={61} height={10} lean={1} />
      <Sporophyte x={51} y={61.5} height={8} lean={2.2} />
      <Sporophyte x={66} y={70} height={9} lean={1.8} />
      <Sporophyte x={72} y={70.5} height={7} lean={-1} />
    </>
  );
}

/** One iris flower: three falls drooping, two standards up, a yellow signal. */
function IrisBloom({ cx, cy, scale = 1 }: { cx: number; cy: number; scale?: number }) {
  return (
    <G transform={`translate(${cx}, ${cy}) scale(${scale})`}>
      {/* Falls. */}
      <Path d="M0 2 Q-13 3 -15 14 Q-5 16 0 4 Z" fill={ART.irisDeep} />
      <Path d="M0 2 Q13 3 15 14 Q5 16 0 4 Z" fill={ART.irisDeep} />
      <Path d="M0 3 Q-5 12 0 18 Q5 12 0 3 Z" fill={ART.iris} />
      {/* Standards. */}
      <Path d="M0 1 Q-8 -8 -4 -14 Q2 -8 0 1 Z" fill={ART.iris} />
      <Path d="M0 1 Q8 -8 4 -14 Q-2 -8 0 1 Z" fill={ART.iris} />
      <Path d="M0 0 Q-2 -10 0 -16 Q2 -10 0 0 Z" fill={ART.irisDeep} opacity={0.8} />
      {/* The signal: the flash of yellow at the throat of a real iris. */}
      <Path d="M-2 4 Q0 9 2 4 Q0 2 -2 4 Z" fill={ART.irisSignal} />
    </G>
  );
}

/** 菖蒲 — iris: a fan of sword leaves with two blooms. */
export function Iris() {
  return (
    <>
      <GroundShadow rx={22} />

      <Path d={`M50 ${GROUND} Q39 58 25 33 Q40 61 52 ${GROUND} Z`} fill={ART.leafDark} />
      <Path d={`M50 ${GROUND} Q62 61 77 39 Q64 65 56 ${GROUND} Z`} fill={ART.leafDark} />
      <Path d={`M50 ${GROUND} Q45 54 41 22 Q52 56 53 ${GROUND} Z`} fill={ART.leaf} />
      <Path d={`M50 ${GROUND} Q56 52 65 25 Q58 58 55 ${GROUND} Z`} fill={ART.leafLight} />

      <IrisBloom cx={38} cy={31} />
      <IrisBloom cx={64} cy={45} scale={0.8} />
    </>
  );
}

/** A cloud-shaped foliage pad, the signature of a pruned Japanese pine. */
function PinePad({ cx, cy, r }: { cx: number; cy: number; r: number }) {
  return (
    <>
      {/* Shadow layer, offset down; the lit layer below covers most of it. */}
      <Circle cx={cx} cy={cy + r * 0.3} r={r} fill={ART.leafDeep} />
      <Circle cx={cx - r * 0.85} cy={cy + r * 0.45} r={r * 0.72} fill={ART.leafDeep} />
      <Circle cx={cx + r * 0.85} cy={cy + r * 0.45} r={r * 0.72} fill={ART.leafDeep} />

      <Circle cx={cx} cy={cy} r={r} fill={ART.leafDark} />
      <Circle cx={cx - r * 0.85} cy={cy + r * 0.2} r={r * 0.7} fill={ART.leafDark} />
      <Circle cx={cx + r * 0.85} cy={cy + r * 0.2} r={r * 0.7} fill={ART.leafDark} />

      <Circle cx={cx - r * 0.3} cy={cy - r * 0.4} r={r * 0.45} fill={ART.leaf} opacity={0.9} />
      <Circle cx={cx + r * 0.5} cy={cy - r * 0.2} r={r * 0.3} fill={ART.leaf} opacity={0.7} />
    </>
  );
}

/** 松 — pine, trained into tiers. The most formal thing in the shop. */
export function Pine() {
  return (
    <>
      <GroundShadow rx={26} />

      <Path
        d={`M50 ${GROUND} Q46 70 53 57 Q59 46 51 34`}
        stroke={ART.trunk}
        strokeWidth={7}
        strokeLinecap="round"
        fill="none"
      />
      <Path
        d={`M52 ${GROUND} Q48 70 55 57 Q61 46 53 34`}
        stroke={ART.trunkDark}
        strokeWidth={2.5}
        strokeLinecap="round"
        fill="none"
        opacity={0.5}
      />
      <Path d="M51 60 L33 55" stroke={ART.trunk} strokeWidth={4} strokeLinecap="round" fill="none" />
      <Path d="M54 50 L70 45" stroke={ART.trunk} strokeWidth={3.5} strokeLinecap="round" fill="none" />

      {/* Lowest pad last-but-one so the tiers overlap the way a real one does. */}
      <PinePad cx={30} cy={54} r={11} />
      <PinePad cx={71} cy={43} r={10} />
      <PinePad cx={50} cy={28} r={12} />
    </>
  );
}

/** A single maple leaf, for the two that are falling. */
function MapleLeaf({ x, y, rotate, fill }: { x: number; y: number; rotate: number; fill: string }) {
  return (
    <G transform={`translate(${x}, ${y}) rotate(${rotate})`}>
      <Path
        d="M0 6 L-2 1 L-6 2 L-4 -2 L-9 -3 L-4 -5 L-6 -9 L-1 -7 L0 -12 L1 -7 L6 -9 L4 -5 L9 -3 L4 -2 L6 2 L2 1 Z"
        fill={fill}
      />
    </G>
  );
}

/** 紅葉 — a maple in full autumn colour. */
export function Maple() {
  return (
    <>
      <GroundShadow rx={24} />

      {/* A forked trunk, visible up into the canopy: one straight stem with a
          round head is a lollipop, and that is exactly what this first was. */}
      <Path
        d={`M50 ${GROUND} Q47 72 50 62`}
        stroke={ART.trunkDark}
        strokeWidth={5.5}
        strokeLinecap="round"
        fill="none"
      />
      <Path d="M50 64 Q42 56 34 46" stroke={ART.trunkDark} strokeWidth={3.4} strokeLinecap="round" fill="none" />
      <Path d="M50 64 Q58 55 66 46" stroke={ART.trunkDark} strokeWidth={3.4} strokeLinecap="round" fill="none" />
      <Path d="M50 64 Q51 50 50 38" stroke={ART.trunkDark} strokeWidth={2.8} strokeLinecap="round" fill="none" />

      {/* Canopy as a bumpy cluster rather than one disc, so the silhouette is
          broken up the way a tree's actually is. */}
      <Circle cx={32} cy={45} r={13} fill={ART.mapleDeep} />
      <Circle cx={68} cy={44} r={12} fill={ART.mapleDeep} />
      <Circle cx={50} cy={33} r={16} fill={ART.mapleDeep} />
      <Circle cx={41} cy={50} r={10} fill={ART.mapleDeep} />
      <Circle cx={60} cy={51} r={9} fill={ART.mapleDeep} />

      <Circle cx={31} cy={42} r={12} fill={ART.mapleRed} />
      <Circle cx={67} cy={41} r={11} fill={ART.mapleRed} />
      <Circle cx={50} cy={29} r={15} fill={ART.mapleRed} />
      <Circle cx={40} cy={47} r={9} fill={ART.mapleRed} />
      <Circle cx={60} cy={48} r={8} fill={ART.mapleRed} />

      <Circle cx={42} cy={26} r={8} fill={ART.mapleOrange} opacity={0.85} />
      <Circle cx={62} cy={34} r={6} fill={ART.mapleOrange} opacity={0.7} />
      <Circle cx={28} cy={38} r={5} fill={ART.mapleOrange} opacity={0.6} />

      {/* Leaves sitting on the canopy. The silhouette alone says "tree"; the
          five-lobed leaf is the only thing that says "maple". */}
      <MapleLeaf x={38} y={36} rotate={-18} fill={ART.mapleDeep} />
      <MapleLeaf x={58} y={26} rotate={22} fill={ART.mapleOrange} />
      <MapleLeaf x={64} y={47} rotate={-8} fill={ART.mapleDeep} />

      <MapleLeaf x={18} y={70} rotate={-25} fill={ART.mapleOrange} />
      <MapleLeaf x={81} y={74} rotate={35} fill={ART.mapleRed} />
    </>
  );
}

/** 桜 — a cherry tree in blossom, worth a hanami party. */
export function Sakura() {
  return (
    <>
      <GroundShadow rx={25} />

      <Path
        d={`M50 ${GROUND} Q46 71 52 58 Q57 49 50 40`}
        stroke={ART.trunkDark}
        strokeWidth={6}
        strokeLinecap="round"
        fill="none"
      />
      <Path d="M51 60 L38 52" stroke={ART.trunkDark} strokeWidth={3} strokeLinecap="round" fill="none" />
      <Path d="M52 52 L65 45" stroke={ART.trunkDark} strokeWidth={3} strokeLinecap="round" fill="none" />

      {/* Three soft clouds rather than one blob: blossom has no silhouette. */}
      <Circle cx={36} cy={40} r={16} fill={ART.sakuraDeep} />
      <Circle cx={64} cy={38} r={15} fill={ART.sakuraDeep} />
      <Circle cx={50} cy={27} r={17} fill={ART.sakuraDeep} />
      <Circle cx={36} cy={37} r={15} fill={ART.sakura} />
      <Circle cx={64} cy={35} r={14} fill={ART.sakura} />
      <Circle cx={50} cy={24} r={16} fill={ART.sakura} />
      <Circle cx={43} cy={20} r={8} fill={ART.sakuraPale} opacity={0.8} />
      <Circle cx={60} cy={28} r={6} fill={ART.sakuraPale} opacity={0.6} />

      <Blossom cx={34} cy={33} r={5} />
      <Blossom cx={56} cy={21} r={4.5} />
      <Blossom cx={67} cy={37} r={4.5} />
      <Blossom cx={45} cy={44} r={4} />

      {/* Petals on the way down. */}
      <Ellipse cx={22} cy={66} rx={3} ry={2} fill={ART.sakura} transform="rotate(-30, 22, 66)" />
      <Ellipse cx={80} cy={60} rx={2.6} ry={1.8} fill={ART.sakuraDeep} transform="rotate(25, 80, 60)" />
      <Ellipse cx={28} cy={79} rx={2.4} ry={1.6} fill={ART.sakuraPale} transform="rotate(10, 28, 79)" />
    </>
  );
}
