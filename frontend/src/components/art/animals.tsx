import React from 'react';
import { Circle, Ellipse, G, Path } from 'react-native-svg';

import { ART, GROUND, GroundShadow } from './shared';

/**
 * The animals.
 *
 * These are the only drawings that move — `index.tsx` gives each one an ambient
 * loop (a hop, a sway, a hover) chosen by `MOTION` below. They are also the
 * ones that look *sad* rather than merely drained when the garden is neglected,
 * which is why each carries an `unhappy` variant of its face.
 *
 * None of them draws its own water. A koi belongs on top of a pond the player
 * placed, not inside a pond of its own — that is what the layering is for.
 */

/** How each animal idles. Read by `index.tsx`. */
export const MOTION: Record<string, 'hop' | 'sway' | 'hover' | 'swim'> = {
  sparrow: 'hop',
  frog: 'hop',
  dragonfly: 'hover',
  koi: 'swim',
  cat: 'sway',
  deer: 'sway',
};

type Mood = { unhappy?: boolean };

/** Two dots, or two downturned arcs when things are not going well. */
function Eyes({
  left,
  right,
  y,
  r = 2,
  unhappy = false,
  colour = ART.shadow,
}: {
  left: number;
  right: number;
  y: number;
  r?: number;
  unhappy?: boolean;
  colour?: string;
}) {
  if (!unhappy) {
    return (
      <>
        <Circle cx={left} cy={y} r={r} fill={colour} />
        <Circle cx={right} cy={y} r={r} fill={colour} />
      </>
    );
  }
  // Closed, down-tilted eyes: the cheapest way to read "tired" at this size.
  return (
    <>
      <Path
        d={`M${left - r} ${y - r * 0.4} Q${left} ${y + r} ${left + r} ${y - r * 0.4}`}
        stroke={colour}
        strokeWidth={r * 0.8}
        strokeLinecap="round"
        fill="none"
      />
      <Path
        d={`M${right - r} ${y - r * 0.4} Q${right} ${y + r} ${right + r} ${y - r * 0.4}`}
        stroke={colour}
        strokeWidth={r * 0.8}
        strokeLinecap="round"
        fill="none"
      />
    </>
  );
}

/** 雀 — a sparrow, round and brown and always about to leave. */
export function Sparrow({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={14} ry={3.5} />
      {/* Legs. */}
      <Path d={`M46 ${GROUND} L46 74`} stroke={ART.strawDark} strokeWidth={2} strokeLinecap="round" />
      <Path d={`M54 ${GROUND} L54 74`} stroke={ART.strawDark} strokeWidth={2} strokeLinecap="round" />

      {/* Tail, then body over it. */}
      <Path d="M38 60 L16 52 L20 66 L38 68 Z" fill={ART.trunk} />
      <Ellipse cx={54} cy={62} rx={20} ry={16} fill={ART.trunkLight} />
      <Path d="M54 46 Q72 50 74 62 Q74 74 60 77 Q70 64 60 50 Q58 47 54 46 Z" fill={ART.trunk} />
      {/* Pale breast only — a pale cheek patch as well made it read as a duck. */}
      <Ellipse cx={50} cy={68} rx={11} ry={8} fill={ART.bambooCut} />
      {/* Wing. */}
      <Path d="M50 58 Q64 56 68 66 Q60 72 50 66 Z" fill={ART.trunkDark} />

      {/* A small head set on the body, rather than one continuous egg. */}
      <Circle cx={37} cy={46} r={13} fill={ART.trunkLight} />
      <Path d="M37 33 Q47 36 48 46 Q44 38 37 33 Z" fill={ART.trunk} />
      {/* The dark cap and cheek spot of a tree sparrow. */}
      <Path d="M28 40 Q37 31 46 40 Q37 36 28 40 Z" fill={ART.trunkDark} />
      <Circle cx={32} cy={52} r={2.6} fill={ART.trunkDark} />

      <Eyes left={32} right={43} y={45} r={2.2} unhappy={unhappy} />
      {/* A short conical beak, not a flat bill. */}
      <Path d="M25 46 L15 50 L25 52 Z" fill={ART.strawDark} />
    </>
  );
}

/** 蛙 — a frog. Happiest on a lily pad, which is where you should put it. */
export function Frog({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={18} ry={4} />
      {/* Back legs, splayed. */}
      <Path d={`M30 ${GROUND - 2} Q22 76 30 70 Q38 68 36 76 Z`} fill={ART.leafDark} />
      <Path d={`M70 ${GROUND - 2} Q78 76 70 70 Q62 68 64 76 Z`} fill={ART.leafDark} />

      <Ellipse cx={50} cy={68} rx={26} ry={18} fill={ART.leaf} />
      <Ellipse cx={50} cy={74} rx={20} ry={10} fill={ART.bambooCut} opacity={0.55} />
      {/* Eye bumps on top of the head, the way a frog's actually sit. */}
      <Circle cx={37} cy={52} r={9} fill={ART.leaf} />
      <Circle cx={63} cy={52} r={9} fill={ART.leaf} />
      <Circle cx={37} cy={50} r={6} fill={ART.glowWarm} />
      <Circle cx={63} cy={50} r={6} fill={ART.glowWarm} />
      <Eyes left={37} right={63} y={50} r={3} unhappy={unhappy} />

      {/* Mouth: a wide grin, or a flat line when it is fed up. */}
      {unhappy ? (
        <Path d="M38 70 Q50 66 62 70" stroke={ART.leafDeep} strokeWidth={2} fill="none" strokeLinecap="round" />
      ) : (
        <Path d="M36 64 Q50 76 64 64" stroke={ART.leafDeep} strokeWidth={2} fill="none" strokeLinecap="round" />
      )}
      <Ellipse cx={42} cy={60} rx={3} ry={2} fill={ART.leafDark} opacity={0.4} />
      <Ellipse cx={60} cy={62} rx={3.5} ry={2} fill={ART.leafDark} opacity={0.4} />
    </>
  );
}

/** 蜻蛉 — a dragonfly. The one thing in the garden that is never on the ground. */
export function Dragonfly({ unhappy }: Mood) {
  return (
    <>
      {/* Its shadow is small and far below it, which is what sells the hover. */}
      <Ellipse cx={50} cy={GROUND} rx={9} ry={2.5} fill={ART.shadow} opacity={0.14} />

      <G transform="translate(0, -6)">
        {/* Wings: four, paired, almost transparent. */}
        <Ellipse cx={30} cy={44} rx={20} ry={5} fill={ART.waterPale} opacity={0.65} transform="rotate(-14, 30, 44)" />
        <Ellipse cx={70} cy={44} rx={20} ry={5} fill={ART.waterPale} opacity={0.65} transform="rotate(14, 70, 44)" />
        <Ellipse cx={33} cy={54} rx={17} ry={4} fill={ART.waterPale} opacity={0.5} transform="rotate(10, 33, 54)" />
        <Ellipse cx={67} cy={54} rx={17} ry={4} fill={ART.waterPale} opacity={0.5} transform="rotate(-10, 67, 54)" />

        {/* Abdomen, segmented. */}
        <Path d="M50 50 L54 78 L50 82 L46 78 Z" fill={ART.waterDeep} />
        <Path d="M47 58 L53 58 L53 60 L47 60 Z" fill={ART.water} />
        <Path d="M47 66 L53 66 L53 68 L47 68 Z" fill={ART.water} />
        <Path d="M47 74 L52 74 L52 76 L48 76 Z" fill={ART.water} />

        <Ellipse cx={50} cy={47} rx={7} ry={6} fill={ART.water} />
        <Circle cx={50} cy={38} r={7} fill={ART.waterDeep} />
        <Eyes left={46} right={54} y={36} r={2.6} unhappy={unhappy} colour={ART.white} />
      </G>
    </>
  );
}

/** 鯉 — a koi, seen from above. Place it on a pond. */
export function Koi({ unhappy }: Mood) {
  return (
    <>
      <Ellipse cx={50} cy={64} rx={30} ry={10} fill={ART.shadow} opacity={0.1} />

      {/* Tail first, so the body overlaps where they join. */}
      <Path d="M32 56 Q20 44 12 46 Q22 56 12 66 Q21 68 32 56 Z" fill={ART.white} />
      <Path d="M32 56 Q22 48 16 49 Q24 56 17 62 Q24 64 32 56 Z" fill={ART.vermilionLight} opacity={0.5} />

      <Path d="M80 56 Q74 42 54 43 Q34 45 26 56 Q34 67 54 69 Q74 70 80 56 Z" fill={ART.white} />

      {/* Kōhaku markings: white with red patches, the classic pattern. */}
      <Path d="M65 46 Q74 47 77 54 Q70 58 63 53 Q61 48 65 46 Z" fill={ART.vermilion} />
      <Path d="M44 44 Q53 43 55 50 Q48 54 42 51 Q39 46 44 44 Z" fill={ART.vermilion} />
      <Path d="M33 58 Q41 58 43 64 Q36 66 31 63 Q30 59 33 58 Z" fill={ART.vermilionLight} />

      <Ellipse cx={58} cy={40} rx={6} ry={3.5} fill={ART.white} opacity={0.85} transform="rotate(-20, 58, 40)" />
      <Ellipse cx={58} cy={72} rx={6} ry={3.5} fill={ART.white} opacity={0.85} transform="rotate(20, 58, 72)" />
      <Eyes left={74} right={74} y={unhappy ? 52 : 51} r={2} unhappy={unhappy} colour={ART.stoneDeep} />
    </>
  );
}

/** 猫 — a cat, sitting where it was not planned. */
export function Cat({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={20} ry={4} />

      {/* Tail, curled round the front. */}
      <Path
        d={`M64 ${GROUND - 4} Q84 82 78 68 Q74 60 68 64`}
        stroke={ART.trunk}
        strokeWidth={7}
        strokeLinecap="round"
        fill="none"
      />

      {/* Sitting body: a wedge, wide at the base. */}
      <Path d={`M32 ${GROUND} Q34 50 50 48 Q66 50 68 ${GROUND} Z`} fill={ART.trunkLight} />
      <Path d={`M50 48 Q66 50 68 ${GROUND} L50 ${GROUND} Z`} fill={ART.trunk} opacity={0.4} />
      <Ellipse cx={50} cy={80} rx={13} ry={6} fill={ART.bambooCut} opacity={0.6} />
      {/* Front paws. */}
      <Ellipse cx={42} cy={83} rx={6} ry={4} fill={ART.bambooCut} />
      <Ellipse cx={58} cy={83} rx={6} ry={4} fill={ART.bambooCut} />

      {/* Head and ears. */}
      <Path d="M34 44 L32 26 L46 36 Z" fill={ART.trunkLight} />
      <Path d="M66 44 L68 26 L54 36 Z" fill={ART.trunkLight} />
      <Path d="M36 41 L35 31 L43 37 Z" fill={ART.sakura} />
      <Path d="M64 41 L65 31 L57 37 Z" fill={ART.sakura} />
      <Ellipse cx={50} cy={44} rx={19} ry={16} fill={ART.trunkLight} />
      <Ellipse cx={50} cy={50} rx={11} ry={8} fill={ART.bambooCut} opacity={0.75} />

      <Eyes left={43} right={57} y={43} r={2.6} unhappy={unhappy} />
      <Path d="M48 50 L52 50 L50 53 Z" fill={ART.sakuraDeep} />
      {/* Whiskers. */}
      <Path d="M38 52 L26 50" stroke={ART.bambooCut} strokeWidth={1.2} strokeLinecap="round" />
      <Path d="M38 55 L27 56" stroke={ART.bambooCut} strokeWidth={1.2} strokeLinecap="round" />
      <Path d="M62 52 L74 50" stroke={ART.bambooCut} strokeWidth={1.2} strokeLinecap="round" />
      <Path d="M62 55 L73 56" stroke={ART.bambooCut} strokeWidth={1.2} strokeLinecap="round" />
    </>
  );
}

/** 鹿 — a sika deer, the kind that wanders around Nara. */
export function Deer({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={24} ry={4} />

      {/* Legs. */}
      <Path d={`M36 ${GROUND} L36 64`} stroke={ART.trunk} strokeWidth={4.5} strokeLinecap="round" />
      <Path d={`M46 ${GROUND} L46 64`} stroke={ART.trunkDark} strokeWidth={4} strokeLinecap="round" />
      <Path d={`M62 ${GROUND} L62 64`} stroke={ART.trunk} strokeWidth={4.5} strokeLinecap="round" />
      <Path d={`M70 ${GROUND} L70 64`} stroke={ART.trunkDark} strokeWidth={4} strokeLinecap="round" />

      {/* Body. */}
      <Ellipse cx={52} cy={58} rx={25} ry={14} fill={ART.trunkLight} />
      <Ellipse cx={52} cy={63} rx={19} ry={7} fill={ART.bambooCut} opacity={0.5} />
      {/* The spots a sika deer is known for. */}
      <Circle cx={44} cy={53} r={2.2} fill={ART.bambooCut} />
      <Circle cx={54} cy={51} r={2.2} fill={ART.bambooCut} />
      <Circle cx={63} cy={54} r={2.2} fill={ART.bambooCut} />
      <Circle cx={49} cy={59} r={2} fill={ART.bambooCut} opacity={0.8} />
      <Circle cx={59} cy={60} r={2} fill={ART.bambooCut} opacity={0.8} />
      {/* Tail. */}
      <Path d="M76 52 Q82 48 80 56 Q77 57 76 52 Z" fill={ART.bambooCut} />

      {/* Neck and head, lowered a little when unhappy. */}
      <G transform={unhappy ? 'translate(0, 7)' : undefined}>
        <Path d="M30 58 Q24 46 26 36 L34 36 Q34 48 38 56 Z" fill={ART.trunkLight} />
        <Ellipse cx={28} cy={32} rx={11} ry={8} fill={ART.trunkLight} />
        <Ellipse cx={20} cy={34} rx={5} ry={4} fill={ART.trunk} />
        {/* Antlers. */}
        <Path d="M30 25 Q30 14 24 10" stroke={ART.straw} strokeWidth={2.6} strokeLinecap="round" fill="none" />
        <Path d="M30 19 Q26 15 20 16" stroke={ART.straw} strokeWidth={2.2} strokeLinecap="round" fill="none" />
        <Path d="M34 25 Q36 14 42 11" stroke={ART.straw} strokeWidth={2.6} strokeLinecap="round" fill="none" />
        <Path d="M35 19 Q39 15 45 17" stroke={ART.straw} strokeWidth={2.2} strokeLinecap="round" fill="none" />
        {/* Ear. */}
        <Ellipse cx={38} cy={28} rx={6} ry={4} fill={ART.trunk} transform="rotate(-25, 38, 28)" />
        <Eyes left={24} right={32} y={30} r={2} unhappy={unhappy} />
      </G>
    </>
  );
}
