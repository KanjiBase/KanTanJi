import React from 'react';
import { Ellipse, G, Path } from 'react-native-svg';

import { ART } from './shared';

/**
 * The water category.
 *
 * These ignore the ground line the planting pieces share: water is dug *into*
 * the ground rather than standing on it, so a pond fills its box and carries its
 * own bank of turned earth.
 *
 * Only the pond draws water. The lotus is pads and a bloom, nothing else — it is
 * meant to be dropped **on top of** a pond the player placed, and the same goes
 * for the koi in `animals.tsx`. Each piece drawing its own private puddle is
 * what a grid forces on you; with free placement and layers, composing them is
 * the whole point.
 */

const POOL = 'M14 54 Q18 36 42 33 Q70 29 84 46 Q94 64 70 76 Q42 86 24 74 Q10 68 14 54 Z';
const POOL_BANK = 'M11 54 Q15 33 42 30 Q72 26 87 45 Q98 65 71 79 Q41 89 22 77 Q6 69 11 54 Z';

/** Two arcs of still water catching the light. */
function Ripples({ opacity = 0.55 }: { opacity?: number }) {
  return (
    <>
      <Path
        d="M30 62 Q44 69 60 65"
        stroke={ART.waterPale}
        strokeWidth={1.8}
        strokeLinecap="round"
        fill="none"
        opacity={opacity}
      />
      <Path
        d="M38 70 Q50 75 62 72"
        stroke={ART.waterPale}
        strokeWidth={1.4}
        strokeLinecap="round"
        fill="none"
        opacity={opacity * 0.8}
      />
    </>
  );
}

/** Soil bank + water. */
function Pool() {
  return (
    <>
      <Path d={POOL_BANK} fill={ART.trunk} opacity={0.55} />
      <Path d={POOL} fill={ART.waterDeep} />
      {/* The lit half of the surface, inset from the deep edge. */}
      <Path
        d="M20 54 Q24 41 44 38 Q68 35 80 49 Q88 63 68 72 Q44 80 28 70 Q16 65 20 54 Z"
        fill={ART.water}
      />
    </>
  );
}

/** 池 — a patch of still water with stones set around the edge. */
export function Pond() {
  return (
    <>
      <Pool />
      <Ripples />

      {/* Stones placed on the bank, the way a real pond edge is composed. */}
      <Ellipse cx={20} cy={41} rx={8} ry={6} fill={ART.stone} />
      <Ellipse cx={19} cy={39} rx={6} ry={4} fill={ART.stoneLight} />
      <Ellipse cx={80} cy={70} rx={9} ry={6} fill={ART.stoneDark} />
      <Ellipse cx={79} cy={68} rx={7} ry={4} fill={ART.stone} />
      <Ellipse cx={55} cy={27} rx={7} ry={4.5} fill={ART.stone} />
      <Ellipse cx={54} cy={26} rx={5} ry={3} fill={ART.stoneLight} />

      {/* A sprig of grass at the waterline, to break the outline. */}
      <Path d="M32 34 Q30 25 34 20" stroke={ART.leafDark} strokeWidth={1.8} fill="none" />
      <Path d="M35 34 Q36 26 41 22" stroke={ART.leaf} strokeWidth={1.8} fill="none" />
    </>
  );
}

/** A lily pad: a disc with the wedge notch every real pad has. */
function LilyPad({ cx, cy, r, fill }: { cx: number; cy: number; r: number; fill: string }) {
  return (
    // Flattened vertically so the pad lies on the water instead of facing us.
    <G transform={`translate(${cx}, ${cy}) scale(1, 0.58)`}>
      <Path
        d={`M0 0 L${r} ${-r * 0.22} A ${r} ${r} 0 1 0 ${r} ${r * 0.22} Z`}
        fill={fill}
      />
    </G>
  );
}

/** 蓮 — lotus: pads and one bloom. Float it on a pond. */
export function Lotus() {
  return (
    <>
      <LilyPad cx={30} cy={66} r={13} fill={ART.leafDark} />
      <LilyPad cx={68} cy={70} r={11} fill={ART.leaf} />
      <LilyPad cx={48} cy={74} r={9} fill={ART.leafDark} />

      {/* Stem, then the bloom: five back petals, three front, a gold centre. */}
      <Path d="M50 62 Q49 54 50 48" stroke={ART.leafDark} strokeWidth={2.4} fill="none" />

      <G transform="translate(50, 44)">
        <Ellipse cx={-13} cy={2} rx={7} ry={4} fill={ART.lotusDeep} transform="rotate(-30, -13, 2)" />
        <Ellipse cx={13} cy={2} rx={7} ry={4} fill={ART.lotusDeep} transform="rotate(30, 13, 2)" />
        <Ellipse cx={-7} cy={-6} rx={5.5} ry={9} fill={ART.lotusDeep} transform="rotate(-22, -7, -6)" />
        <Ellipse cx={7} cy={-6} rx={5.5} ry={9} fill={ART.lotusDeep} transform="rotate(22, 7, -6)" />
        <Ellipse cx={0} cy={-9} rx={5} ry={10} fill={ART.lotus} />
        <Ellipse cx={-6} cy={-2} rx={5} ry={7} fill={ART.lotus} transform="rotate(-18, -6, -2)" />
        <Ellipse cx={6} cy={-2} rx={5} ry={7} fill={ART.lotus} transform="rotate(18, 6, -2)" />
        <Ellipse cx={0} cy={0} rx={4} ry={3} fill={ART.irisSignal} />
      </G>
    </>
  );
}
