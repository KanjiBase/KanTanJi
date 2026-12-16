import React from 'react';
import { Circle, ClipPath, Defs, Ellipse, G, Path, Rect } from 'react-native-svg';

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

/**
 * One dragonfly wing, from its root on the thorax out along `angle` (degrees
 * clockwise from the right). `side` -1 mirrors it for the left-hand pair, so
 * the leading edge always faces the head.
 *
 * A hind wing is broader at the root than a fore wing; the dark spot near the
 * tip of the leading edge (the pterostigma) is the detail that says
 * "dragonfly" rather than "fly".
 */
function Wing({
  x,
  y,
  angle,
  side,
  length,
  width,
  hind = false,
}: {
  x: number;
  y: number;
  angle: number;
  side: 1 | -1;
  length: number;
  width: number;
  hind?: boolean;
}) {
  const L = length;
  const w = width;
  const outline = hind
    ? `M0 -1.4 C${L * 0.25} ${-w * 1.05} ${L * 0.75} ${-w} ${L} ${-w * 0.3} Q${L + 1.2} ${w * 0.25} ${L - 1.5} ${w * 0.6} C${L * 0.6} ${w * 1.05} ${L * 0.2} ${w * 1.7} 0 2.6 Z`
    : `M0 -1.2 C${L * 0.3} ${-w * 1.05} ${L * 0.8} ${-w * 1.1} ${L} ${-w * 0.35} Q${L + 1.2} ${w * 0.15} ${L - 1.2} ${w * 0.5} C${L * 0.7} ${w * 0.8} ${L * 0.3} ${w * 0.6} 0 1.2 Z`;
  return (
    <G transform={`translate(${x}, ${y}) scale(${side}, 1) rotate(${angle})`}>
      <Path d={outline} fill={ART.waterPale} opacity={0.6} />
      <Path
        d={`M1 -0.4 Q${L * 0.5} ${-w * 0.55} ${L - 2} ${-w * 0.45}`}
        stroke={ART.waterDeep}
        strokeWidth={0.5}
        fill="none"
        opacity={0.45}
      />
      <Path
        d={`M1 0.4 Q${L * 0.45} ${w * 0.35} ${L - 3} ${w * 0.1}`}
        stroke={ART.waterDeep}
        strokeWidth={0.4}
        fill="none"
        opacity={0.3}
      />
      <Ellipse cx={L - 4} cy={-w * 0.55} rx={1.5} ry={0.55} fill={ART.waterDeep} />
    </G>
  );
}

/**
 * 蜻蛉 — a dragonfly, seen from above. The one thing in the garden that is
 * never on the ground.
 *
 * The parts in proportion are what make it natural: a head that is nearly all
 * eye, a stout thorax the four wings grow from, and a long, thin, ringed
 * abdomen. The first drawing had a kite-shaped abdomen, widest near the tail.
 * When the garden is neglected the wings sag.
 */
export function Dragonfly({ unhappy }: Mood) {
  const sag = unhappy ? 12 : 0;
  return (
    <>
      {/* Its shadow is small and far below it, which is what sells the hover. */}
      <Ellipse cx={50} cy={GROUND} rx={9} ry={2.5} fill={ART.shadow} opacity={0.14} />

      <G transform="translate(0, -6)">
        {/* Hind wings first, so the fore wings overlap them at the root. */}
        <Wing x={51} y={49} angle={8 + sag} side={1} length={34} width={5} hind />
        <Wing x={49} y={49} angle={8 + sag} side={-1} length={34} width={5} hind />
        <Wing x={51.2} y={44.5} angle={-9 + sag} side={1} length={38} width={4.4} />
        <Wing x={48.8} y={44.5} angle={-9 + sag} side={-1} length={38} width={4.4} />

        {/* Abdomen: long, thin and ringed, with a dark tip. */}
        <Path d="M47.9 51 Q47.4 55 48.3 58.5 L48.7 79 Q49.1 82.6 50 83 Q50.9 82.6 51.3 79 L51.7 58.5 Q52.6 55 52.1 51 Z" fill={ART.water} />
        <Path d="M48.7 74 L51.3 74 L51.3 79 Q50.9 82.6 50 83 Q49.1 82.6 48.7 79 Z" fill={ART.waterDeep} />
        {[59, 63.5, 68, 72].map((y) => (
          <Path key={y} d={`M48.5 ${y} L51.5 ${y}`} stroke={ART.waterDeep} strokeWidth={0.9} />
        ))}
        <Path d="M49.1 56 L49.4 72" stroke={ART.waterPale} strokeWidth={0.7} strokeLinecap="round" opacity={0.7} />
        <Path d="M49.2 83 L48.4 85.2 M50.8 83 L51.6 85.2" stroke={ART.waterDeep} strokeWidth={0.7} strokeLinecap="round" />

        {/* Thorax, with the shoulder stripes. */}
        <Ellipse cx={50} cy={46} rx={4.6} ry={6.2} fill={ART.waterDeep} />
        <Path d="M48 41.5 Q47.2 46 48.4 50.5" stroke={ART.water} strokeWidth={1.1} strokeLinecap="round" fill="none" />
        <Path d="M52 41.5 Q52.8 46 51.6 50.5" stroke={ART.water} strokeWidth={1.1} strokeLinecap="round" fill="none" />

        {/* Head: two big compound eyes meeting on top, the face below them. */}
        <Ellipse cx={50} cy={39.6} rx={3.4} ry={2.2} fill={ART.water} />
        <Circle cx={47} cy={37} r={3.6} fill={ART.waterDeep} />
        <Circle cx={53} cy={37} r={3.6} fill={ART.waterDeep} />
        {unhappy ? (
          <Eyes left={47} right={53} y={36.6} r={1.6} unhappy colour={ART.waterPale} />
        ) : (
          <>
            <Circle cx={45.9} cy={35.7} r={1.2} fill={ART.white} opacity={0.9} />
            <Circle cx={51.9} cy={35.7} r={1.2} fill={ART.white} opacity={0.9} />
          </>
        )}
      </G>
    </>
  );
}

/**
 * The koi's body seen from above, nose at the right: a blunt round head,
 * widest at the shoulders, tapering to a narrow wrist before the tail, and
 * bent a little, mid-stroke. A straight lens shape pointed at both ends was
 * the first attempt, and it read as a leaf.
 */
const KOI_BODY =
  'M85 57 C85 51.5 80 48 72 47.5 C60 47 46 47.5 35 49.5 L31.5 50.5 L32.5 54 L36 54.5 C46 57.5 60 66 72 66.5 C80 66.5 85 62.5 85 57 Z';

/** One translucent fin, with a few rays fanning out from its root. */
function KoiFin({ d, rays }: { d: string; rays: string }) {
  return (
    <>
      <Path d={d} fill={ART.white} opacity={0.82} />
      <Path d={rays} stroke={ART.stoneLight} strokeWidth={0.5} strokeLinecap="round" fill="none" opacity={0.8} />
    </>
  );
}

/**
 * 鯉 — a kōhaku koi, seen from above. Place it on a pond.
 *
 * From above a koi shows both eyes, one on each side of the head, and the
 * barbels at its mouth. The red patches are clipped to the body so they can
 * wrap over its sides the way a real pattern does.
 */
export function Koi({ unhappy }: Mood) {
  return (
    <>
      <Defs>
        <ClipPath id="koiBody">
          <Path d={KOI_BODY} />
        </ClipPath>
      </Defs>

      {/* Its shadow on the bottom of the pond, offset from it. */}
      <Path d={KOI_BODY} fill={ART.shadow} opacity={0.12} transform="translate(3, 5)" />
      <Path d="M33 51 Q24 46 14 42.5 Q17 47.5 21 52 Q16.5 55.5 12.5 60 Q23 59 33 55.5 Z" fill={ART.shadow} opacity={0.08} transform="translate(3, 5)" />

      {/* Fins under the body, so it overlaps them where they join. */}
      <KoiFin
        d="M33 50.5 Q24 46 14 42.5 Q17 47.5 21 52 Q16.5 55.5 12.5 60 Q23 59 33 55 Z"
        rays="M31 51.5 L16 44.5 M31 52.5 L21 51.5 M31 53.8 L15.5 58.5"
      />
      <KoiFin d="M74 48.5 Q71 40 62 38 Q63 44 67 49 Z" rays="M72 48 L64 40 M70 48.6 L63.5 43" />
      <KoiFin d="M74 65.5 Q72 73.5 63 76.5 Q63.5 70.5 67 65 Z" rays="M72 66 L64.5 74.5 M70 65.6 L64 71" />
      <KoiFin d="M51 48 Q48 43.5 43 43 Q44.5 46.5 47 48.5 Z" rays="M50 48 L44.5 44.2" />
      <KoiFin d="M54 61.5 Q52 66.5 46.5 68 Q47 64 49.5 60 Z" rays="M53 62 L47.5 66.8" />

      <Path d={KOI_BODY} fill={ART.white} />

      {/* Kōhaku markings: white with red patches, the classic pattern. */}
      <G clipPath="url(#koiBody)">
        <Path d="M80.5 53 Q78 49 72.5 50 Q68 53 69.5 58.5 Q72 64 77.5 62 Q81.5 59 80.5 53 Z" fill={ART.vermilion} />
        <Path d="M66 44 Q55 43 48 46 Q45.5 53 50 58.5 Q57 62 63.5 58 Q68.5 52 66 44 Z" fill={ART.vermilion} />
        <Path d="M45 47 Q39 46.5 35 49 Q36 54.5 41 56 Q46 53.5 45 47 Z" fill={ART.vermilionLight} />
        {/* The shade down one side, which rounds the body. */}
        <Path d="M85 59 C84 64 79 67.5 72 67.5 C60 67 46 58.5 36 55.5 L36 57 C48 61 60 70 72 70 C82 70 86 64 85 59 Z" fill={ART.stoneLight} opacity={0.5} />
      </G>

      {/* Barbels at the mouth, then the eyes on the sides of the head. */}
      <Path d="M84.4 54.5 Q87.5 53 88.6 50.8 M84.4 59.5 Q87.5 61 88.6 63.2" stroke={ART.white} strokeWidth={0.7} strokeLinecap="round" fill="none" />
      {unhappy ? (
        <Path d="M79 51.4 L82 51.9 M79 62.8 L82 62.3" stroke={ART.stoneDeep} strokeWidth={1.1} strokeLinecap="round" />
      ) : (
        <>
          <Circle cx={80.5} cy={51.7} r={1.5} fill={ART.stoneDeep} />
          <Circle cx={80.5} cy={62.5} r={1.5} fill={ART.stoneDeep} />
        </>
      )}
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
 * One hind foot of a sitting panda, sole to the viewer: a black oval with the
 * pale pad and three toe beans, turned out by `tilt` degrees.
 */
function PandaFoot({ cx, cy, tilt }: { cx: number; cy: number; tilt: number }) {
  return (
    <G transform={`rotate(${tilt}, ${cx}, ${cy})`}>
      <Ellipse cx={cx} cy={cy} rx={8.6} ry={10} fill={ART.inkFur} />
      <Ellipse cx={cx} cy={cy + 2.6} rx={4.4} ry={3.7} fill={ART.inkFurLight} />
      <Circle cx={cx - 3.7} cy={cy - 3.9} r={1.5} fill={ART.inkFurLight} />
      <Circle cx={cx} cy={cy - 5.4} r={1.6} fill={ART.inkFurLight} />
      <Circle cx={cx + 3.7} cy={cy - 3.9} r={1.5} fill={ART.inkFurLight} />
    </G>
  );
}

/**
 * パンダ — a panda, which came for the bamboo and stayed. Sitting, and
 * holding a stalk of it.
 *
 * The black is one piece of fur, not separate patches: it runs from one
 * paw up the arm, over the shoulder, across the chest under the chin, over
 * the other shoulder and down to the other paw. Drawn as loose shapes it read
 * as a scarf and two claws stuck on, so it is drawn as that one shape.
 */
export function Panda({ unhappy }: Mood) {
  // The stalk is drawn twice: whole, behind everything, so its foot stays
  // behind the panda's foot; and again in front of the arm, cut off above the
  // foot, so the forearm it is held against stays behind it.
  const stalk = (
    <>
      <Culm x0={72} x1={77} top={14} base={GROUND - 1} width={4.2} nodes={[0.22, 0.48, 0.74]} />
      <BambooLeaf x={77} y={16} angle={-60} length={13} width={2.6} fill={ART.leaf} />
      <BambooLeaf x={77} y={16} angle={-20} length={14} width={2.8} fill={ART.leafDark} />
      <BambooLeaf x={76.5} y={17} angle={20} length={12} width={2.4} fill={ART.leafLight} />
      <BambooLeaf x={75.2} y={33} angle={-15} length={11} width={2.2} fill={ART.leaf} />
    </>
  );
  return (
    <>
      <Defs>
        <ClipPath id="pandaStalk">
          {/* Down to below the elbow, and not as far as the foot. */}
          <Rect x={0} y={0} width={100} height={68.8} />
        </ClipPath>
      </Defs>
      <GroundShadow rx={30} ry={4.5} />
      {stalk}

      {/* Body: round, and heavier at the bottom, the way it sits. */}
      <Path d="M27 84 Q18 73 23 60 Q29 47 46 46 Q63 47 69 60 Q74 73 65 84 Q56 88 46 88 Q36 88 27 84 Z" fill={ART.white} />
      <Path d="M22 70 Q27 85 46 86 Q65 85 70 70 Q66 81 46 82 Q27 81 22 70 Z" fill={ART.fluff} />

      {/* Hind legs, stuck out in front with the soles showing. */}
      <PandaFoot cx={27} cy={77} tilt={-24} />
      <PandaFoot cx={65} cy={77} tilt={24} />

      {/* The black, as one shape: the left forearm folded on the belly, up
          that arm over a rounded shoulder, behind the head, over the right
          shoulder, then the right arm bent at the elbow, the upper arm down
          the side of the body and the forearm up to the bamboo. Its lower edge
          crosses the chest just under the chin, so the shoulders are joined
          in front as well as behind. */}
      <Path
        d="M21 60 C20 50 26 45 34 44.5 L58 44.5 C63.5 44.2 67 45 69.5 46.6 C71 45.2 72.5 44.9 74.4 45.1 C77.8 45.2 79.6 48 78.4 52.6 L72.3 66 C71.6 68.6 69.6 69.4 67.6 68.6 C65.8 67.8 65.2 66 65.2 64.6 C65 61.2 64.2 58.6 61.5 57 C56 54.3 41 54.3 35.5 57 C34 58 33.3 59.2 33.5 60.5 Q35 64 40 64 C44 64 46.5 66.5 46 69.5 C45.5 72.5 43 74 39.5 74 Q32 75 27 72.5 C22 70 20 66 21 60 Z"
        fill={ART.inkFur}
      />
      {/* Light along the top of each shoulder rounds it. The lines down the
          arms are each forearm's edge, where it lies in front of the upper arm. */}
      <Path d="M22.6 57 Q23.6 49.5 30.5 46.6" stroke={ART.inkFurLight} strokeWidth={1.6} strokeLinecap="round" fill="none" opacity={0.85} />
      <Path d="M61 46.2 Q65.5 45.4 69 46.9" stroke={ART.inkFurLight} strokeWidth={1.4} strokeLinecap="round" fill="none" />
      <Path d="M24.5 65.5 Q29.5 68 36.5 64.6" stroke={ART.inkFurLight} strokeWidth={1.2} strokeLinecap="round" fill="none" />
      <Path d="M67.2 64.5 Q68.4 57.5 71.4 52.2" stroke={ART.inkFurLight} strokeWidth={1.2} strokeLinecap="round" fill="none" />

      {/* The stalk again, over the forearm it is held against. */}
      <G clipPath="url(#pandaStalk)">{stalk}</G>

      {/* Paws: the one gripping the bamboo goes over the stalk. */}
      <Ellipse cx={74.4} cy={50.5} rx={5} ry={5.4} fill={ART.inkFur} />
      <Ellipse cx={73.5} cy={48.5} rx={2.5} ry={1.7} fill={ART.inkFurLight} />
      <Ellipse cx={41.5} cy={67.6} rx={2.8} ry={1.9} fill={ART.inkFurLight} />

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

/**
 * One deer leg, side on: a slender cannon bone bending at the joint, and a
 * dark hoof. `joint` is the knee on a foreleg, the hock on a hind leg.
 */
function DeerLeg({
  top,
  joint,
  foot,
  width,
  fill,
}: {
  top: [number, number];
  joint: [number, number];
  foot: number;
  width: number;
  fill: string;
}) {
  return (
    <>
      <Path
        d={`M${top[0]} ${top[1]} L${joint[0]} ${joint[1]} L${foot} ${GROUND - 2.5}`}
        stroke={fill}
        strokeWidth={width}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
      <Path
        d={`M${foot - width * 0.55} ${GROUND - 3} L${foot + width * 0.5} ${GROUND - 3} L${foot + width * 0.75} ${GROUND} L${foot - width * 0.75} ${GROUND} Z`}
        fill={ART.trunkDark}
      />
    </>
  );
}

/**
 * 鹿 — a sika deer stag, the kind that wanders around Nara. Side on, facing
 * left.
 *
 * What makes it a sika rather than a brown animal with dots: the rows of
 * white spots along the back, the white rump patch edged in black, slender
 * legs with real joints, and antlers with a brow tine. Seen side on it has
 * one eye. The first drawing gave it two, which made a face on the side of
 * its head.
 */
export function Deer({ unhappy }: Mood) {
  return (
    <>
      <GroundShadow rx={26} ry={4} />

      {/* The far legs, in shadow behind the body. */}
      <DeerLeg top={[44, 62]} joint={[44.5, 74]} foot={44} width={3.6} fill={ART.trunk} />
      <DeerLeg top={[64, 62]} joint={[67.5, 75]} foot={65.5} width={3.6} fill={ART.trunk} />

      {/* Body: deep at the chest, a level back, a rounded haunch. */}
      <Path d="M33 58 Q32 48 42 47 Q56 44.5 68 46 Q79 47 79 56 Q79 64 72 67.5 Q60 69.5 46 68.5 Q36 67.5 33 58 Z" fill={ART.trunkLight} />
      {/* The pale belly, and the dark line down the spine. */}
      <Path d="M38 65 Q52 70 70 67 Q62 70.5 48 69.5 Q41 69 38 65 Z" fill={ART.bambooCut} opacity={0.6} />
      <Path d="M44 47.4 Q58 45 73 47.6" stroke={ART.trunk} strokeWidth={1.8} strokeLinecap="round" fill="none" />

      {/* Spots in rows along the back, the way a sika's are. */}
      <Circle cx={47} cy={50.5} r={1.6} fill={ART.bambooCut} />
      <Circle cx={53} cy={49.6} r={1.7} fill={ART.bambooCut} />
      <Circle cx={59} cy={49.5} r={1.7} fill={ART.bambooCut} />
      <Circle cx={65} cy={50} r={1.6} fill={ART.bambooCut} />
      <Circle cx={44} cy={55.5} r={1.5} fill={ART.bambooCut} opacity={0.9} />
      <Circle cx={50} cy={54.8} r={1.7} fill={ART.bambooCut} opacity={0.9} />
      <Circle cx={56} cy={54.4} r={1.7} fill={ART.bambooCut} opacity={0.9} />
      <Circle cx={62} cy={54.6} r={1.7} fill={ART.bambooCut} opacity={0.9} />
      <Circle cx={68} cy={55.5} r={1.5} fill={ART.bambooCut} opacity={0.9} />
      <Circle cx={53} cy={60} r={1.4} fill={ART.bambooCut} opacity={0.7} />
      <Circle cx={59} cy={60} r={1.4} fill={ART.bambooCut} opacity={0.7} />

      {/* The white rump patch with its black edge, and the short tail. */}
      <Path d="M74 48.5 Q80 50 79.5 56.5 Q79 62 75 62.5 Q71 56 74 48.5 Z" fill={ART.white} />
      <Path d="M74 48.5 Q71 56 75 62.5" stroke={ART.inkFur} strokeWidth={1.1} strokeLinecap="round" fill="none" opacity={0.8} />
      <Path d="M77 48.6 Q81.5 49.5 81 54.5 Q79.5 55 78 52 Z" fill={ART.white} />

      {/* The near legs, over the body: the haunch carries the hind one. */}
      <DeerLeg top={[38, 62]} joint={[37.4, 74]} foot={38} width={4} fill={ART.trunkLight} />
      <Path d="M63 51 Q75 50 75 61 Q74.5 69 71.5 73.5 L67.5 73 Q67 66 62.5 60 Z" fill={ART.trunkLight} />
      <Path d="M70 56 Q73.5 63 71 72" stroke={ART.trunk} strokeWidth={1.3} strokeLinecap="round" fill="none" opacity={0.6} />
      <DeerLeg top={[70, 70]} joint={[72.5, 75.5]} foot={70.5} width={4} fill={ART.trunkLight} />

      {/* Neck and head: dropped forward when unhappy, about the base of the
          neck, so it stays joined to the body. */}
      <G transform={unhappy ? 'rotate(-20, 40, 57)' : undefined}>
        <Path d="M33.5 62 Q30 50 26.5 39 L36.5 28 Q39 40 47 49 Z" fill={ART.trunkLight} />
        <Path d="M33.5 62 Q30 50 26.5 39 L29 37.5 Q32 49 36 60 Z" fill={ART.bambooCut} opacity={0.35} />

        {/* Ears behind the antlers: the far one first, in shadow. */}
        <Ellipse cx={40.5} cy={25.5} rx={6} ry={2.6} fill={ART.trunk} transform="rotate(-28, 40.5, 25.5)" />

        {/* Antlers: a main beam swept back, a brow tine forward, a tine on top.
            The far one sits behind and darker. */}
        <Path d="M36 26 C36 19 39 14 45 10" stroke={ART.strawDark} strokeWidth={2} strokeLinecap="round" fill="none" />
        <Path d="M36.2 22 Q32.6 19.6 31.6 16" stroke={ART.strawDark} strokeWidth={1.7} strokeLinecap="round" fill="none" />
        <Path d="M39.8 14.6 Q39.6 11 41.2 7.6" stroke={ART.strawDark} strokeWidth={1.6} strokeLinecap="round" fill="none" />
        <Path d="M33 26.5 C32 19 34.5 12.5 40.5 7.5" stroke={ART.straw} strokeWidth={2.4} strokeLinecap="round" fill="none" />
        <Path d="M32.8 22 Q28.6 19.8 27 15.6" stroke={ART.straw} strokeWidth={1.9} strokeLinecap="round" fill="none" />
        <Path d="M35.6 13.2 Q35 9.4 36.4 5.8" stroke={ART.straw} strokeWidth={1.8} strokeLinecap="round" fill="none" />

        {/* The head: a wedge tapering to the muzzle. */}
        <Path d="M38.5 29 Q37 24 31 24.5 Q25.5 25 22 29.5 L17.6 35 Q16.4 38.3 19.2 39.6 Q23.5 41.2 28.5 39.4 Q35.5 37 38.5 33 Z" fill={ART.trunkLight} />
        <Path d="M21.5 30.5 L17.6 35 Q16.4 38.3 19.2 39.6 Q21.8 40.6 24 39.8 Q22.4 35 21.5 30.5 Z" fill={ART.trunk} opacity={0.55} />
        <Path d="M19.5 39.7 Q24 41 28.4 39.4" stroke={ART.bambooCut} strokeWidth={1.4} strokeLinecap="round" fill="none" opacity={0.8} />
        <Ellipse cx={18.4} cy={36.4} rx={1.8} ry={1.5} fill={ART.inkFur} />

        {/* The near ear, big and turned out, with its pale inside. */}
        <Path d="M36.5 28.5 Q41 23 47.5 23.5 Q45.5 29 38.5 31 Z" fill={ART.trunkLight} />
        <Path d="M38.5 28.8 Q42 25 46 24.8 Q44 28.4 39.5 29.8 Z" fill={ART.bambooCut} opacity={0.75} />

        <Eye cx={29.5} cy={30.5} r={1.9} unhappy={unhappy} />
      </G>
    </>
  );
}
