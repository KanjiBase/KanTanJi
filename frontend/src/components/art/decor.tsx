import React from 'react';
import { Circle, ClipPath, Defs, Ellipse, G, Path, Rect } from 'react-native-svg';

import { ART, Blossom, GROUND, GroundShadow } from './shared';

/**
 * The decoration category: built things rather than growing ones.
 *
 * These are the pieces that carry the Japanese reading of the garden — a rock
 * composition, a stone lantern, a New Year kadomatsu and a torii gate — so they
 * are drawn with straighter edges and flatter shading than the plants, which is
 * also what makes them stand out on a board full of foliage.
 */

/** 石 — a rock composition set in a bed of raked sand. */
export function Stone() {
  return (
    <>
      {/* The sand bed. The rake lines are clipped to this ellipse rather than
          run edge to edge, which is what stopped them reading as whiskers
          sticking out of the rock. */}
      <Defs>
        <ClipPath id="sandBed">
          <Ellipse cx={50} cy={74} rx={45} ry={15} />
        </ClipPath>
      </Defs>
      <Ellipse cx={50} cy={74} rx={45} ry={15} fill={ART.gravel} />
      <G clipPath="url(#sandBed)">
        {/* Rake grooves are shadows in the sand, so they are drawn darker than
            the bed rather than lighter. */}
        <Path d="M2 66 Q50 58 98 66" stroke={ART.stoneDark} strokeWidth={1.7} fill="none" opacity={0.45} />
        <Path d="M2 72 Q50 63 98 72" stroke={ART.stoneDark} strokeWidth={1.7} fill="none" opacity={0.45} />
        <Path d="M2 78 Q50 69 98 78" stroke={ART.stoneDark} strokeWidth={1.7} fill="none" opacity={0.45} />
        <Path d="M2 84 Q50 75 98 84" stroke={ART.stoneDark} strokeWidth={1.7} fill="none" opacity={0.45} />
      </G>

      <GroundShadow cx={44} rx={26} ry={4} opacity={0.14} />

      {/* Angular, not domed: a faceted rock reads as stone, a smooth one as a
          hill. Three planes — lit top-left, body, shadowed right. */}
      <Path d="M22 82 L20 63 L33 52 L49 47 L64 54 L71 68 L69 82 Z" fill={ART.stone} />
      <Path d="M49 47 L64 54 L71 68 L69 82 L50 82 Z" fill={ART.stoneDark} />
      <Path d="M22 82 L20 63 L33 52 L41 56 L31 68 L28 82 Z" fill={ART.stoneLight} />
      <Path d="M33 52 L49 47 L41 56 Z" fill={ART.stoneLight} opacity={0.6} />

      {/* A low companion, set apart and smaller — never a matching pair. */}
      <Path d="M74 84 L73 74 L80 69 L88 73 L89 84 Z" fill={ART.stoneDark} />
      <Path d="M74 84 L73 74 L80 69 L82 73 L78 84 Z" fill={ART.stone} />
    </>
  );
}

/** 灯籠 — a stone lantern, lit. */
export function Lantern() {
  return (
    <>
      <GroundShadow rx={22} />

      {/* Base plinth and pedestal. */}
      <Path d={`M31 ${GROUND} L35 78 L65 78 L69 ${GROUND} Z`} fill={ART.stoneDark} />
      <Rect x={41} y={60} width={18} height={19} fill={ART.stone} />
      <Rect x={52} y={60} width={7} height={19} fill={ART.stoneDark} />

      {/* Chūdai: the platform the firebox stands on. */}
      <Path d="M33 60 L37 54 L63 54 L67 60 Z" fill={ART.stoneLight} />
      <Rect x={33} y={59} width={34} height={2.5} fill={ART.stoneDark} />

      {/* Hibukuro: the firebox, with the light inside it. */}
      <Rect x={38} y={38} width={24} height={17} fill={ART.stone} />
      <Rect x={54} y={38} width={8} height={17} fill={ART.stoneDark} />
      <Circle cx={48} cy={46} r={10} fill={ART.glow} opacity={0.35} />
      <Path d="M43 51 L43 43 Q47 39 51 43 L51 51 Z" fill={ART.glow} />
      <Path d="M44.5 51 L44.5 44 Q47 41.5 49.5 44 L49.5 51 Z" fill={ART.glowWarm} opacity={0.8} />

      {/* Kasa: the roof. The ends sweep up — that upturn is the whole look.
          It rests on the firebox: its underside runs flat across the top of
          the hibukuro, and the shadow under the eaves overlaps it. The first
          roof was an arch, and the gap under it left the top floating. */}
      <Path d="M21 35 Q24 39 32 39 L68 39 Q76 39 79 35 Q67 33 57 26.5 L43 26.5 Q33 33 21 35 Z" fill={ART.stoneLight} />
      <Path d="M50 26.5 L57 26.5 Q67 33 79 35 Q76 39 68 39 L50 39 Z" fill={ART.stone} />
      <Path d="M24 37.2 Q27 39.4 32 39.4 L68 39.4 Q73 39.4 76 37.2 Q74 40.8 68 40.8 L32 40.8 Q26 40.8 24 37.2 Z" fill={ART.stoneDark} />

      {/* Hōju: the finial, seated on the flat top of the roof. */}
      <Path d="M45 27 L46.6 23.6 L53.4 23.6 L55 27 Z" fill={ART.stoneDark} />
      <Circle cx={50} cy={19.8} r={4.5} fill={ART.stone} />
      <Circle cx={48.5} cy={18.3} r={2} fill={ART.stoneLight} />
    </>
  );
}

/** One bamboo culm, cut on the diagonal the way a kadomatsu's always is. */
function BambooCulm({ x, top, w = 8 }: { x: number; top: number; w?: number }) {
  const drop = w * 0.85;
  // The angle of the cut, so the oval face sits flush on it.
  const angle = (Math.atan2(drop, w) * 180) / Math.PI;
  const faceX = x + w / 2;
  const faceY = top + drop / 2;
  const spin = `rotate(${-angle}, ${faceX}, ${faceY})`;

  return (
    <>
      <Path d={`M${x} ${top + drop} L${x + w} ${top} L${x + w} 72 L${x} 72 Z`} fill={ART.bambooGreen} />
      <Path
        d={`M${x + w * 0.58} ${top + drop * 0.42} L${x + w} ${top} L${x + w} 72 L${x + w * 0.58} 72 Z`}
        fill={ART.leafDark}
        opacity={0.35}
      />
      {/* Nodes. */}
      <Rect x={x} y={top + drop + 11} width={w} height={1.8} fill={ART.leafDark} opacity={0.55} />
      <Rect x={x} y={top + drop + 24} width={w} height={1.8} fill={ART.leafDark} opacity={0.55} />

      {/* The cut: a pale rim with the hollow of the culm inside it. Without the
          dark centre this was just a white blob on a green stick. */}
      <Ellipse cx={faceX} cy={faceY} rx={w / 2} ry={2.4} fill={ART.bambooCut} transform={spin} />
      <Ellipse cx={faceX} cy={faceY} rx={w / 2 - 1.5} ry={1.3} fill={ART.trunkDark} opacity={0.75} transform={spin} />
    </>
  );
}

/** 門松 — kadomatsu: three cut culms bound with straw, set for the New Year. */
export function Kadomatsu() {
  return (
    <>
      <GroundShadow rx={24} />

      {/* Three heights, never equal — the staggered cut is the whole motif. */}
      <BambooCulm x={31} top={30} />
      <BambooCulm x={46} top={16} />
      <BambooCulm x={61} top={38} />

      {/* Pine sprigs tucked in at the front, breaking the straight culms. */}
      <Path d="M30 66 Q20 60 16 52" stroke={ART.leafDeep} strokeWidth={2.2} strokeLinecap="round" fill="none" />
      <Path d="M32 68 Q24 64 18 60" stroke={ART.leafDark} strokeWidth={2} strokeLinecap="round" fill="none" />
      <Path d="M70 66 Q80 61 85 53" stroke={ART.leafDeep} strokeWidth={2.2} strokeLinecap="round" fill="none" />
      <Path d="M68 69 Q77 65 83 61" stroke={ART.leafDark} strokeWidth={2} strokeLinecap="round" fill="none" />
      <Circle cx={16} cy={51} r={3.5} fill={ART.leafDark} />
      <Circle cx={85} cy={52} r={3.5} fill={ART.leafDark} />

      {/* Straw binding: three turns, the middle one proud of the others. */}
      <Rect x={24} y={58} width={52} height={6} rx={1.5} fill={ART.straw} />
      <Rect x={22} y={65} width={56} height={7} rx={1.5} fill={ART.straw} />
      <Rect x={24} y={58} width={52} height={1.6} fill={ART.strawDark} opacity={0.7} />
      <Rect x={22} y={65} width={56} height={1.6} fill={ART.strawDark} opacity={0.7} />
      <Rect x={22} y={70} width={56} height={1.6} fill={ART.strawDark} opacity={0.5} />

      {/* The red of a plum blossom — the one warm note in the whole piece. */}
      <Blossom cx={50} cy={68} r={6} fill={ART.vermilion} centre={ART.glowWarm} />

      {/* Base wrap. */}
      <Path d={`M24 72 L76 72 L72 ${GROUND} L28 ${GROUND} Z`} fill={ART.strawDark} />
      <Path d={`M50 72 L76 72 L72 ${GROUND} L50 ${GROUND} Z`} fill={ART.trunkDark} opacity={0.25} />
    </>
  );
}

/** 鳥居 — the gate. The most expensive thing in the shop, and it should look it. */
export function Torii() {
  return (
    <>
      <GroundShadow rx={32} ry={4} />

      {/* Footing stones. */}
      <Ellipse cx={32} cy={GROUND - 1} rx={10} ry={4} fill={ART.stoneDark} />
      <Ellipse cx={68} cy={GROUND - 1} rx={10} ry={4} fill={ART.stoneDark} />

      {/* Columns, tapering and leaning very slightly inward. */}
      <Path d={`M26 ${GROUND} L30 38 L37 38 L38 ${GROUND} Z`} fill={ART.vermilion} />
      <Path d={`M34 ${GROUND} L34 38 L37 38 L38 ${GROUND} Z`} fill={ART.vermilionDark} />
      <Path d={`M62 ${GROUND} L63 38 L70 38 L74 ${GROUND} Z`} fill={ART.vermilion} />
      <Path d={`M68 ${GROUND} L68 38 L70 38 L74 ${GROUND} Z`} fill={ART.vermilionDark} />

      {/* Nuki: the lower tie beam, pegged through both columns. */}
      <Rect x={22} y={48} width={56} height={7} fill={ART.vermilion} />
      <Rect x={22} y={53} width={56} height={2.5} fill={ART.vermilionDark} />

      {/* Gakuzuka: the strut between the beams. */}
      <Rect x={46} y={41} width={8} height={8} fill={ART.vermilionLight} />
      <Rect x={51} y={41} width={3} height={8} fill={ART.vermilionDark} />

      {/* Shimaki + kasagi: two beams, both sweeping up at the ends. */}
      <Path d="M14 38 Q50 47 86 38 L86 42 Q50 51 14 42 Z" fill={ART.vermilionDark} />
      <Path d="M12 31 Q50 41 88 31 L88 38 Q50 48 12 38 Z" fill={ART.vermilion} />
      <Path d="M12 31 Q50 41 88 31 L88 33.5 Q50 43.5 12 33.5 Z" fill={ART.vermilionLight} />
    </>
  );
}
