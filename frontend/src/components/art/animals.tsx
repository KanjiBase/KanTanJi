import React from 'react';
import { Circle, Ellipse, G, Path } from 'react-native-svg';

import { ART, BambooLeaf, Culm, GROUND, GroundShadow } from './shared';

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
  dog: 'sway',
  panda: 'sway',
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

/** One eye, for an animal seen side on: a dot with a glint, or a tired arc. */
function Eye({ cx, cy, r = 2.2, unhappy = false }: { cx: number; cy: number; r?: number; unhappy?: boolean }) {
  if (unhappy) {
    return (
      <Path
        d={`M${cx - r} ${cy - r * 0.3} Q${cx} ${cy + r} ${cx + r} ${cy - r * 0.3}`}
        stroke={ART.inkFur}
        strokeWidth={r * 0.75}
        strokeLinecap="round"
        fill="none"
      />
    );
  }
  return (
    <>
      <Circle cx={cx} cy={cy} r={r} fill={ART.inkFur} />
      <Circle cx={cx - r * 0.35} cy={cy - r * 0.35} r={r * 0.35} fill={ART.white} />
    </>
  );
}

/**
 * 雀 — a tree sparrow, side on and puffed up round against the cold: the
 * fukura-suzume of New Year cards.
 *
 * What makes it a tree sparrow rather than any small brown bird: the chestnut
 * cap, the white cheek with its black spot, and the black bib under the beak.
 * The tail points up and back, away from the head; the first drawing had both
 * at the same end, and it read as a duck.
 */
export function Sparrow({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={18} ry={3.5} />

      {/* Thin legs, toes forward. */}
      <Path d={`M45 74 L44 ${GROUND - 0.5} M44 ${GROUND - 0.5} L39 ${GROUND + 0.5} M44 ${GROUND - 0.5} L47.5 ${GROUND + 0.3}`} stroke={ART.strawDark} strokeWidth={1.8} strokeLinecap="round" fill="none" />
      <Path d={`M56 74 L56 ${GROUND - 0.5} M56 ${GROUND - 0.5} L51 ${GROUND + 0.5} M56 ${GROUND - 0.5} L59.5 ${GROUND + 0.3}`} stroke={ART.strawDark} strokeWidth={1.8} strokeLinecap="round" fill="none" />

      {/* Tail, raised. */}
      <Path d="M66 60 L86 43 Q91 42 90 47 L72 68 Z" fill={ART.trunkDark} />
      <Path d="M68 61 L86 45.5 L87.5 47.5 L71 64.5 Z" fill={ART.trunk} />

      {/* The round body: buff underneath, a paler chest, a shaded belly. */}
      <Ellipse cx={52} cy={61} rx={25} ry={18} fill={ART.buff} />
      <Path d="M30 66 Q38 79 54 79 Q70 79 76 66 Q66 75 52 75 Q38 75 30 66 Z" fill={ART.buffDark} />
      <Ellipse cx={40} cy={62} rx={9} ry={7} fill={ART.white} opacity={0.55} />

      {/* Brown back and folded wing, streaked, with the two white wing bars. */}
      <Path d="M42 46 Q58 39 71 48 Q79 56 75 66 Q64 70 55 64 Q47 57 42 46 Z" fill={ART.trunkLight} />
      <Path d="M50 54 Q62 48 74 56 Q76 64 72 68 Q60 70 53 63 Q49 59 50 54 Z" fill={ART.trunk} />
      <Path d="M55 56 Q60 53 66 55" stroke={ART.trunkDark} strokeWidth={1.6} strokeLinecap="round" fill="none" />
      <Path d="M57 61 Q63 58 70 60" stroke={ART.trunkDark} strokeWidth={1.6} strokeLinecap="round" fill="none" />
      <Path d="M53 58.5 Q61 54.5 71 57.5" stroke={ART.white} strokeWidth={1.1} strokeLinecap="round" fill="none" opacity={0.9} />
      <Path d="M55 64 Q63 61 72 63.5" stroke={ART.white} strokeWidth={1} strokeLinecap="round" fill="none" opacity={0.8} />
      <Path d="M48 47 L52 51 M56 44.5 L59 49 M63 45.5 L65 50" stroke={ART.trunkDark} strokeWidth={1.4} strokeLinecap="round" />

      {/* The head, set into the body with no neck to speak of. */}
      <Circle cx={34} cy={45} r={14} fill={ART.white} />
      <Path d="M20.5 44 Q20 30 34 30.5 Q47 31 48 44 Q46 39.5 38 39.5 Q28 39.5 20.5 44 Z" fill={ART.chestnut} />
      <Path d="M27 34 Q34 31 41 33 Q35 33.5 30 36 Z" fill={ART.chestnutLight} />
      {/* Black cheek spot and bib. */}
      <Ellipse cx={38} cy={49} rx={3.6} ry={3} fill={ART.inkFur} />
      <Path d="M21 49 Q24 56 30 56.5 Q27 52 26 47.5 Z" fill={ART.inkFur} />

      <Eye cx={27.5} cy={43} r={2.3} unhappy={unhappy} />
      {/* A short, stout seed-eater's beak. */}
      <Path d="M22 43 L13 46.5 L22.5 49 Z" fill={ART.beak} />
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

/**
 * 犬 — a dog: a shiba, sitting very straight and very pleased with itself.
 *
 * The shiba's markings do the work: red coat, cream cheeks, muzzle and chest
 * (urajiro), the cream dots over the eyes, and the tail curled over the back.
 */
export function Dog({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={24} ry={4} />

      {/* Tail curled up over the back, cream on the inside of the curl. */}
      <Path d="M62 54 Q72 56 79 50 Q86 42 80 35 Q73 30 67 36 Q64 41 69 44 Q73 41 75 44 Q75 49 68 50 Q63 50 60 48 Z" fill={ART.shiba} />
      <Path d="M70 42 Q72 38.5 76 39.5 Q79 42 77 46 Q75 42 70 42 Z" fill={ART.bambooCut} />

      {/* Sitting body: the haunch behind, the chest in front. */}
      <Path d={`M38 ${GROUND} Q33 66 42 52 Q50 44 62 48 Q76 54 76 70 Q77 ${GROUND} 68 ${GROUND} Z`} fill={ART.shiba} />
      <Path d={`M58 ${GROUND} Q56 70 64 62 Q72 58 75 68 Q77 ${GROUND} 70 ${GROUND} Z`} fill={ART.shibaDark} opacity={0.45} />
      <Path d={`M38 ${GROUND} Q35 66 43 54 Q52 58 51 ${GROUND} Z`} fill={ART.bambooCut} />

      {/* Front legs and paws, and the back paw peeping out. */}
      <Path d={`M39 ${GROUND} L40 66 L45 66 L45 ${GROUND} Z`} fill={ART.shibaLight} />
      <Path d={`M47 ${GROUND} L47 66 L52 66 L52.5 ${GROUND} Z`} fill={ART.shiba} />
      <Ellipse cx={42} cy={GROUND - 1} rx={4.2} ry={2.4} fill={ART.white} />
      <Ellipse cx={50} cy={GROUND - 1} rx={4.2} ry={2.4} fill={ART.white} />
      <Ellipse cx={67} cy={GROUND - 1.2} rx={7} ry={2.8} fill={ART.bambooCut} />

      {/* Red collar with a little bell. */}
      <Path d="M33 48 Q44 54 55 47 L56 51.5 Q44 58.5 32.5 52 Z" fill={ART.vermilion} />
      <Circle cx={44} cy={55.5} r={2.6} fill={ART.glowWarm} />
      <Path d="M42.5 56 L45.5 56" stroke={ART.strawDark} strokeWidth={0.8} strokeLinecap="round" />

      {/* Ears, pricked, then the head over their bases. */}
      <Path d="M29 31 L30 13 L42 24 Z" fill={ART.shiba} />
      <Path d="M31.5 28 L32 18 L38.5 24.5 Z" fill={ART.shibaDark} />
      <Path d="M46 24 L56 11 L59 29 Z" fill={ART.shiba} />
      <Path d="M49 24.5 L55.5 16 L57 27 Z" fill={ART.shibaDark} />
      <Ellipse cx={43} cy={35} rx={16} ry={13.5} fill={ART.shiba} />
      <Path d="M44 22 Q54 24 58 34 Q56 28 48 25 Z" fill={ART.shibaLight} opacity={0.8} />

      {/* Cream cheeks and muzzle, pointing left; the nose on the end of it. */}
      <Ellipse cx={42} cy={42} rx={11} ry={6} fill={ART.bambooCut} />
      <Ellipse cx={30} cy={39} rx={9.5} ry={6.2} fill={ART.bambooCut} />
      <Ellipse cx={21.5} cy={37} rx={2.8} ry={2.2} fill={ART.inkFur} />
      {unhappy ? (
        <Path d="M23 43 Q28 42 32 44" stroke={ART.inkFur} strokeWidth={1.3} strokeLinecap="round" fill="none" />
      ) : (
        <>
          <Path d="M22.5 41 Q26 45 30.5 42" stroke={ART.inkFur} strokeWidth={1.3} strokeLinecap="round" fill="none" />
          <Path d="M25.5 43.6 Q27 47.5 29 43.4 Z" fill={ART.sakuraDeep} />
        </>
      )}

      {/* The cream dots over the eyes every shiba has. */}
      <Ellipse cx={33} cy={27.5} rx={2.4} ry={1.5} fill={ART.bambooCut} />
      <Ellipse cx={45.5} cy={27.5} rx={2.4} ry={1.5} fill={ART.bambooCut} />
      <Eyes left={33} right={45.5} y={32} r={2.3} unhappy={unhappy} colour={ART.inkFur} />
    </>
  );
}

/**
 * パンダ — a panda, which came for the bamboo and stayed. Sitting, and
 * holding a stalk of it.
 */
export function Panda({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={28} ry={4.5} />

      {/* The stalk first: the paw goes over it. */}
      <Culm x0={70} x1={76} top={14} base={GROUND - 2} width={4.2} nodes={[0.22, 0.48, 0.74]} />
      <BambooLeaf x={76} y={16} angle={-60} length={13} width={2.6} fill={ART.leaf} />
      <BambooLeaf x={76} y={16} angle={-20} length={14} width={2.8} fill={ART.leafDark} />
      <BambooLeaf x={75.5} y={17} angle={20} length={12} width={2.4} fill={ART.leafLight} />
      <BambooLeaf x={73.5} y={34} angle={-15} length={11} width={2.2} fill={ART.leaf} />

      {/* Body, with the black band over the shoulders. */}
      <Ellipse cx={46} cy={64} rx={26} ry={22} fill={ART.white} />
      <Path d="M24 72 Q30 84 46 85 Q62 84 70 72 Q60 80 46 80 Q32 80 24 72 Z" fill={ART.fluff} />
      <Path d="M22 58 Q24 46 34 44 L58 44 Q68 46 70 56 Q64 50 58 51 L34 51 Q26 52 22 58 Z" fill={ART.inkFur} />

      {/* Back legs: black, with pale pads on the soles. */}
      <Ellipse cx={28} cy={79} rx={11} ry={7.5} fill={ART.inkFur} />
      <Ellipse cx={64} cy={80} rx={11} ry={7} fill={ART.inkFur} />
      <Ellipse cx={26} cy={79} rx={4.5} ry={3.6} fill={ART.inkFurLight} />
      <Ellipse cx={66} cy={80} rx={4.5} ry={3.4} fill={ART.inkFurLight} />

      {/* Arms: one resting on the belly, one up round the bamboo. */}
      <Path d="M24 54 Q20 64 30 70 Q38 72 42 66 Q34 64 32 56 Z" fill={ART.inkFur} />
      <Path d="M60 50 Q70 46 76 48 Q80 52 76 56 Q70 56 64 58 Z" fill={ART.inkFur} />
      <Ellipse cx={74} cy={52} rx={5} ry={4.5} fill={ART.inkFurLight} />

      {/* Head: ears first, then the face, then the eye patches. */}
      <Circle cx={31} cy={21} r={7} fill={ART.inkFur} />
      <Circle cx={61} cy={21} r={7} fill={ART.inkFur} />
      <Ellipse cx={46} cy={35} rx={19} ry={17} fill={ART.white} />
      <Path d="M28 42 Q34 51 46 52 Q58 51 64 42 Q56 48 46 48 Q36 48 28 42 Z" fill={ART.fluff} />
      <Ellipse cx={38.5} cy={35} rx={5.2} ry={7} fill={ART.inkFur} transform="rotate(32, 38.5, 35)" />
      <Ellipse cx={53.5} cy={35} rx={5.2} ry={7} fill={ART.inkFur} transform="rotate(-32, 53.5, 35)" />
      <Eyes left={39.5} right={52.5} y={34} r={1.9} unhappy={unhappy} colour={ART.white} />

      <Ellipse cx={46} cy={42.5} rx={3.2} ry={2.3} fill={ART.inkFur} />
      {unhappy ? (
        <Path d="M42 47.5 Q46 46 50 47.5" stroke={ART.inkFur} strokeWidth={1.2} strokeLinecap="round" fill="none" />
      ) : (
        <Path d="M42.5 46 Q44.5 48.5 46 46 Q47.5 48.5 49.5 46" stroke={ART.inkFur} strokeWidth={1.2} strokeLinecap="round" fill="none" />
      )}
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
