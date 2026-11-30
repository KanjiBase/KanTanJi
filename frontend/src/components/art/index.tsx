import React, { useEffect, useRef } from 'react';
import { Animated, Easing, Text } from 'react-native';
import Svg, { Defs, FeColorMatrix, Filter, G } from 'react-native-svg';

import { Cat, Deer, Dog, Dragonfly, Frog, Koi, MOTION, Panda, Sparrow } from './animals';
import { Kadomatsu, Lantern, Stone, Torii } from './decor';
import { hasPicture, PictureArt, pictureMotion } from './pictures';
import { Bamboo, BambooShoot, Iris, Maple, MossPatch, Pine, Sakura } from './plants';
import { drainMatrix, droopAngle } from './shared';
import { Lotus, Pond, Waterfall } from './water';

/**
 * Garden artwork, keyed by the plant id in `data/plants.json`.
 *
 * The art lives in the frontend rather than the deck data on purpose: the
 * backend's `Plant` row stays a catalogue entry (name, price, category) and the
 * client decides how to draw it. Adding a plant is then a data change plus one
 * entry here, and a plant with no drawing yet still works — it falls back to the
 * emoji the API already sends.
 *
 * An item can also be a PNG picture instead (`pictures.tsx`,
 * `config/gardenImages.ts`). A picture with the id of a drawing replaces it.
 */
type Drawing = (props: { unhappy?: boolean }) => React.ReactElement;

const ARTWORK: Record<string, Drawing> = {
  // plants
  bamboo_shoot: BambooShoot,
  bamboo: Bamboo,
  moss: MossPatch,
  iris: Iris,
  pine: Pine,
  maple: Maple,
  sakura: Sakura,
  // water
  pond: Pond,
  lotus: Lotus,
  waterfall: Waterfall,
  // decor
  stone: Stone,
  lantern: Lantern,
  kadomatsu: Kadomatsu,
  torii: Torii,
  // animals
  sparrow: Sparrow,
  frog: Frog,
  dragonfly: Dragonfly,
  koi: Koi,
  cat: Cat,
  dog: Dog,
  deer: Deer,
  panda: Panda,
};

export function hasArtwork(plantId: string): boolean {
  return hasPicture(plantId) || plantId in ARTWORK;
}

export function isAnimal(plantId: string): boolean {
  return motionOf(plantId) !== null;
}

/** How an animal idles, or `null` for anything that keeps still. */
export function motionOf(plantId: string) {
  if (hasPicture(plantId)) return pictureMotion(plantId);
  return MOTION[plantId] ?? null;
}

/** Below this the garden is visibly suffering, and animals look it. */
const UNHAPPY_BELOW = 0.6;

type Props = {
  plantId: string;
  size: number;
  /** 0–1 from the server. 1 skips the filter entirely. */
  health?: number;
  /** -1…1, how this particular item leans when wilting. */
  lean?: number;
  /** Animals idle on a loop; off for shop icons and previews. */
  animate?: boolean;
  /** Used when nothing is drawn for this id yet. */
  fallbackEmoji?: string;
};

/**
 * One item, drawn at whatever size you ask for.
 *
 * Everything shares the `0 0 100 100` viewBox from `shared.tsx`, so the same
 * component serves a 40 px shop icon and a 160 px tree in the scene with no
 * second set of assets and nothing to re-export when a drawing is tweaked.
 */
export default function PlantArt({
  plantId,
  size,
  health = 1,
  lean = 0,
  animate = false,
  fallbackEmoji,
}: Props) {
  const picture = hasPicture(plantId);
  const Drawing = picture ? undefined : ARTWORK[plantId];
  const motion = motionOf(plantId);

  // Hooks run unconditionally; the value is simply unused for still items.
  const drift = useAmbientMotion(animate ? motion : null, health);

  if (!picture && !Drawing) {
    if (!fallbackEmoji) return null;
    return <Text style={{ fontSize: Math.round(size * 0.62) }}>{fallbackEmoji}</Text>;
  }

  const drained = health < 0.995;
  // Quantised so every item at the same health shares one filter id. Duplicate
  // ids across inline SVGs are harmless when they define the same filter, and
  // on web that is exactly what happens.
  const step = Math.round(health * 20);
  const filterId = `wilt${step}`;
  const angle = droopAngle(health, lean);

  const drawing = (
    <Svg width={size} height={size} viewBox="0 0 100 100">
      {drained ? (
        <Defs>
          <Filter id={filterId}>
            <FeColorMatrix type="matrix" values={drainMatrix(health)} />
          </Filter>
        </Defs>
      ) : null}
      <G
        filter={drained ? `url(#${filterId})` : undefined}
        // Leaning happens about the base, so a drooping tree keeps its feet on
        // the ground instead of sliding sideways.
        transform={angle ? `rotate(${angle.toFixed(2)}, 50, 86)` : undefined}
      >
        {Drawing ? (
          <Drawing unhappy={health < UNHAPPY_BELOW} />
        ) : (
          <PictureArt plantId={plantId} unhappy={health < UNHAPPY_BELOW} />
        )}
      </G>
    </Svg>
  );

  if (!animate || !motion) return drawing;
  return <Animated.View style={drift}>{drawing}</Animated.View>;
}

/**
 * The idle loop for an animal.
 *
 * Driven by `Animated` on a wrapping view rather than by animating SVG
 * attributes: it is the one approach that behaves identically on web and
 * native, and it costs nothing per frame on the JS side once started.
 *
 * A neglected animal moves slowly and barely at all, which is most of what
 * makes it read as miserable.
 *
 * The garden scene applies it to an item's whole touch box rather than to the
 * drawing inside it (`GardenCanvas`), so the place to touch hops and swims
 * along with the animal instead of having to stretch over its whole range.
 */
export function useAmbientMotion(kind: 'hop' | 'sway' | 'hover' | 'swim' | null, health: number) {
  const progress = useRef(new Animated.Value(0)).current;
  // A per-instance offset, so six sparrows are not a chorus line.
  const phase = useRef(Math.random()).current;

  useEffect(() => {
    if (!kind) return;
    const slow = 1 + (1 - health) * 1.8;
    const duration = { hop: 760, sway: 2600, hover: 900, swim: 3200 }[kind] * slow;

    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(progress, {
          toValue: 1,
          duration,
          easing: kind === 'hop' ? Easing.out(Easing.quad) : Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(progress, {
          toValue: 0,
          duration,
          easing: kind === 'hop' ? Easing.in(Easing.quad) : Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ]),
    );
    const start = setTimeout(() => loop.start(), phase * 900);
    return () => {
      clearTimeout(start);
      loop.stop();
    };
  }, [kind, health, progress, phase]);

  if (!kind) return undefined;

  // A sad animal still moves, just not much.
  const vigour = 0.25 + 0.75 * Math.max(0, Math.min(1, health));
  const range = (value: number) => [0, value * vigour];

  if (kind === 'hop') {
    return {
      transform: [
        { translateY: progress.interpolate({ inputRange: [0, 1], outputRange: range(-9) }) },
        { scaleY: progress.interpolate({ inputRange: [0, 1], outputRange: [1, 1 - 0.05 * vigour] }) },
      ],
    };
  }
  if (kind === 'hover') {
    return {
      transform: [
        { translateY: progress.interpolate({ inputRange: [0, 1], outputRange: range(-5) }) },
        { translateX: progress.interpolate({ inputRange: [0, 1], outputRange: range(3) }) },
      ],
    };
  }
  if (kind === 'swim') {
    return {
      transform: [
        { translateX: progress.interpolate({ inputRange: [0, 1], outputRange: range(7) }) },
        {
          rotate: progress.interpolate({
            inputRange: [0, 1],
            outputRange: ['0deg', `${(3 * vigour).toFixed(1)}deg`],
          }),
        },
      ],
    };
  }
  // sway — a slow lean, for the animals that mostly just sit there.
  return {
    transform: [
      {
        rotate: progress.interpolate({
          inputRange: [0, 1],
          outputRange: [`${(-1.5 * vigour).toFixed(1)}deg`, `${(1.5 * vigour).toFixed(1)}deg`],
        }),
      },
    ],
  };
}
