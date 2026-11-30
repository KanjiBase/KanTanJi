import React from 'react';
import { Circle, Ellipse, G, Path } from 'react-native-svg';

import { ART, GroundShadow } from './shared';

/**
 * The water category.
 *
 * The pond ignores the ground line the planting pieces share: water is dug
 * *into* the ground rather than standing on it, so a pond fills its box and
 * carries its own bank of turned earth. The waterfall is the exception: it is
 * mostly rock, and stands on the ground line like a rock does.
 *
 * Only the pond and the waterfall draw water. The lotus is pads and a bloom, nothing else — it is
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

/**
 * 滝 — a waterfall: a sheet of water pouring through a cleft in the rocks
 * into its own plunge pool.
 *
 * Unlike the pond it stands on the ground line, like a rock would, so it can
 * sit at the back of a garden with the pond in front of it.
 */
export function Waterfall() {
  return (
    <>
      <GroundShadow rx={38} ry={5} />

      {/* The lip the water pours over, then the sheet itself, then the two
          rocks over its edges: that overlap is what puts it in a cleft. */}
      <Path d="M36 24 Q50 14 64 24 L62 29 Q50 21 38 29 Z" fill={ART.stoneDeep} />
      <Path d="M40 24 Q50 19 60 24 L61 76 Q50 79 39 76 Z" fill={ART.water} />
      <Path d="M40 24 Q44 22 46 22 L45 77 L39 76 Z" fill={ART.waterDeep} opacity={0.7} />
      <Path d="M45.5 25 L45 72 L46.6 72 L47 25 Z" fill={ART.waterPale} opacity={0.85} />
      <Path d="M51 23 L51.2 74 L53 74 L52.8 23 Z" fill={ART.white} opacity={0.6} />
      <Path d="M56 24 L56.6 70 L58 70 L57.4 24 Z" fill={ART.waterPale} opacity={0.75} />

      {/* Left rock, three tones. */}
      <Path d="M10 80 L13 48 Q15 30 28 23 Q37 19 43 23 L42 78 Z" fill={ART.stoneDark} />
      <Path d="M15 78 L17 50 Q19 34 29 28 Q35 25 40 27 L39 76 Z" fill={ART.stone} />
      <Path d="M20 44 Q22 33 30 29 Q35 27 38 29 Q30 33 26 45 Z" fill={ART.stoneLight} opacity={0.8} />
      {/* Right rock. */}
      <Path d="M90 80 L87 52 Q85 32 72 25 Q63 21 57 25 L58 78 Z" fill={ART.stoneDeep} />
      <Path d="M86 78 L83 54 Q81 37 71 30 Q65 27 60 29 L61 76 Z" fill={ART.stoneDark} />
      <Path d="M64 31 Q70 30 75 35 Q70 34 66 37 Z" fill={ART.stone} opacity={0.9} />

      {/* Moss and a fern on the tops of the rocks. */}
      <Ellipse cx={27} cy={25} rx={9} ry={3.4} fill={ART.mossDark} />
      <Ellipse cx={25} cy={24} rx={6} ry={2.2} fill={ART.moss} />
      <Ellipse cx={74} cy={27} rx={8} ry={3} fill={ART.mossDark} />
      <Ellipse cx={75} cy={26} rx={5} ry={2} fill={ART.moss} />
      <Path d="M78 26 Q80 16 86 13" stroke={ART.leafDark} strokeWidth={1.6} strokeLinecap="round" fill="none" />
      <Path d="M80 25 Q84 19 90 19" stroke={ART.leaf} strokeWidth={1.6} strokeLinecap="round" fill="none" />

      {/* The plunge pool, over the feet of the rocks and the foot of the fall. */}
      <Ellipse cx={50} cy={82} rx={38} ry={8.5} fill={ART.trunk} opacity={0.55} />
      <Ellipse cx={50} cy={81.5} rx={34} ry={7} fill={ART.waterDeep} />
      <Ellipse cx={50} cy={81} rx={29} ry={5.2} fill={ART.water} />
      <Path d="M30 83 Q40 86 50 84.5" stroke={ART.waterPale} strokeWidth={1.4} strokeLinecap="round" fill="none" opacity={0.7} />
      <Path d="M56 85 Q64 86.5 72 83.5" stroke={ART.waterPale} strokeWidth={1.2} strokeLinecap="round" fill="none" opacity={0.6} />

      {/* Foam where it lands, and spray thrown up from it. */}
      <Ellipse cx={43} cy={77.5} rx={6} ry={2.8} fill={ART.white} opacity={0.9} />
      <Ellipse cx={51} cy={78.5} rx={7.5} ry={3.2} fill={ART.white} />
      <Ellipse cx={58.5} cy={77.5} rx={5} ry={2.6} fill={ART.white} opacity={0.9} />
      <Circle cx={37} cy={73} r={1.4} fill={ART.white} opacity={0.8} />
      <Circle cx={64} cy={72} r={1.2} fill={ART.white} opacity={0.8} />
      <Circle cx={47} cy={71.5} r={1} fill={ART.white} opacity={0.7} />
      <Circle cx={56} cy={70.5} r={1.1} fill={ART.white} opacity={0.7} />

      {/* Stones at the pool's edge. */}
      <Ellipse cx={16} cy={84} rx={6} ry={4} fill={ART.stoneDark} />
      <Ellipse cx={15.5} cy={83} rx={4.4} ry={2.6} fill={ART.stone} />
      <Ellipse cx={84} cy={85} rx={5} ry={3.4} fill={ART.stone} />
      <Ellipse cx={83.5} cy={84} rx={3.6} ry={2.1} fill={ART.stoneLight} />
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
