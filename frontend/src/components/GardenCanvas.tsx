import React, { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  PanResponder,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type GestureResponderEvent,
  type ViewInstance,
} from 'react-native';

import { radius, spacing, useTheme } from '../theme';
import type { GardenItem, Ground, Plant } from '../types';
import PlantArt, { hasArtwork, motionOf, useAmbientMotion } from './art';
import { hitBox } from './art/bounds';
import GroundSurface from './art/ground';
import { droopAngle } from './art/shared';

/** Pixel size of a scale-1 item, as a fraction of the scene's height. */
const BASE_FRACTION = 0.3;
/** Drawings put their ground line here, so this is where an item "stands". */
const FOOT = 0.86;
/** Movement under this many pixels is a tap, not a drag. */
const TAP_SLOP = 4;

/**
 * What a dragged item needs on the web: the browser must not take the touch
 * for scrolling the page (it would cancel the drag halfway, and the item would
 * jump back), nor select text while the pointer moves.
 */
const DRAGGABLE_WEB = Platform.OS === 'web' ? ({ touchAction: 'none', userSelect: 'none', cursor: 'grab' } as object) : null;

type Props = {
  items: GardenItem[];
  ground: Ground;
  /** 0–1 from the server; drains the colour out of everything. */
  health: number;
  plantById: (plantId: string) => Plant | undefined;
  width: number;
  height: number;
  selectedId: number | null;
  onSelect: (itemId: number | null) => void;
  /** Settles once the move is queued (or refused). */
  onMove: (itemId: number, x: number, y: number) => void | Promise<void>;
  /** Set while the shop has something ready to drop. */
  placing: Plant | null;
  onPlaceAt: (x: number, y: number) => void;
  emptyHint: string;
  /**
   * The scene is drawn turned a quarter clockwise: the full-screen garden in
   * landscape on a phone held upright. Touches are turned back to match.
   */
  rotated?: boolean;
};

/** A movement on screen as a movement in the scene, which may be drawn turned. */
export function sceneDelta(dx: number, dy: number, rotated: boolean) {
  // Turned clockwise, the scene's x runs down the screen and its y runs left.
  return rotated ? { x: dy, y: -dx } : { x: dx, y: dy };
}

const clamp01 = (value: number) => Math.max(0, Math.min(1, value));

/**
 * The garden scene: free placement, no grid.
 *
 * Items are positioned from fractions of the scene, so the same layout draws
 * correctly at any size. Each one anchors at its **base** rather than its
 * centre, which is what makes a tall tree and a flat stone dropped at the same
 * point look like they are standing on the same spot.
 *
 * Dragging is deliberately owned by the item, not by this component: an
 * `Animated.ValueXY` inside `SceneItem` absorbs every move event, so a drag
 * re-renders one item instead of the whole scene. The parent only hears about
 * it once, on release.
 */
export default function GardenCanvas({
  items,
  ground,
  health,
  plantById,
  width,
  height,
  selectedId,
  onSelect,
  onMove,
  placing,
  onPlaceAt,
  emptyHint,
  rotated = false,
}: Props) {
  const { palette } = useTheme();
  const base = height * BASE_FRACTION;

  /**
   * Where an item has just been dragged to, until the move is queued and the
   * garden draws it there itself. Without this the item would snap back to its
   * old position for a moment every time it is moved.
   *
   * Each entry is dropped when *its* move settles, not whenever the items
   * change: the garden redraws on its own (a sync, the care clock), and
   * dropping every entry then put an item back where it had been, a moment
   * before the move it was waiting for arrived.
   */
  const [pending, setPending] = useState<Record<number, { x: number; y: number }>>({});

  const handleMove = useCallback(
    async (itemId: number, x: number, y: number) => {
      setPending((current) => ({ ...current, [itemId]: { x, y } }));
      try {
        await onMove(itemId, x, y);
      } finally {
        setPending((current) => {
          const mine = current[itemId];
          // A later drag of the same item is still on its way: leave it.
          if (!mine || mine.x !== x || mine.y !== y) return current;
          const rest = { ...current };
          delete rest[itemId];
          return rest;
        });
      }
    },
    [onMove],
  );

  const sceneRef = useRef<ViewInstance>(null);

  /**
   * Where in the scene a tap landed, as fractions.
   *
   * `locationX`/`locationY` is the documented way to ask, and it is what native
   * uses. On the web it cannot be trusted here: react-native-web computes it
   * lazily from the responder event's `currentTarget`, which it has already
   * cleared by the time `Pressable` fires its deferred `onPress` — so the getter
   * returns `undefined`, `undefined / width` is `NaN`, and `JSON.stringify`
   * quietly turns that into `null`. The server then rejects the placement with
   * "Input should be a valid number", which is where this started.
   *
   * So: use `locationX` when it is actually a number, and otherwise measure the
   * scene and work back from `pageX`, which is a plain property and always
   * there. `measureInWindow` is viewport-relative while `pageX` is
   * document-relative, hence the scroll term.
   *
   * A turned scene on the web always takes the second way: the box measured
   * there is the turned one on screen, so the tap is turned back about its
   * centre, which turning does not move.
   */
  const tapBackground = (event: GestureResponderEvent) => {
    if (!placing) {
      onSelect(null);
      return;
    }

    const { locationX, locationY, pageX, pageY } = event.nativeEvent;
    const onWeb = Platform.OS === 'web' && typeof window !== 'undefined';
    // `locationX` is either correct or absent — never wrong — so prefer it.
    if (!(rotated && onWeb) && Number.isFinite(locationX) && Number.isFinite(locationY)) {
      commitPlacement(locationX / width, locationY / height);
      return;
    }

    if (Number.isFinite(pageX) && Number.isFinite(pageY) && sceneRef.current) {
      sceneRef.current.measureInWindow((originX, originY, boxWidth, boxHeight) => {
        const x = pageX - (onWeb ? window.scrollX : 0);
        const y = pageY - (onWeb ? window.scrollY : 0);
        if (!rotated) {
          commitPlacement((x - originX) / width, (y - originY) / height);
          return;
        }
        const turned = sceneDelta(x - (originX + boxWidth / 2), y - (originY + boxHeight / 2), true);
        commitPlacement((width / 2 + turned.x) / width, (height / 2 + turned.y) / height);
      });
      return;
    }

    commitPlacement(Number.NaN, Number.NaN);
  };

  /**
   * The only way a placement reaches the server, so the guard lives here.
   *
   * A coordinate that cannot be worked out falls back to the middle of the
   * scene rather than being dropped. Landing in the wrong place is a drag away
   * from being right; a tap that silently does nothing looks broken, which is
   * exactly how this bug presented.
   */
  const commitPlacement = (x: number, y: number) => {
    const clamp = (value: number) => (Number.isFinite(value) ? clamp01(value) : 0.5);
    onPlaceAt(clamp(x), clamp(y));
  };

  return (
    <View
      ref={sceneRef}
      style={[styles.scene, { width, height, borderColor: palette.border }]}
      // Nothing may escape the scene: a tree dragged to the edge is clipped
      // rather than drawn over the toolbar.
      pointerEvents="box-none"
    >
      <View style={StyleSheet.absoluteFill} pointerEvents="none">
        <GroundSurface ground={ground} width={width} height={height} health={health} />
      </View>

      <Pressable
        style={StyleSheet.absoluteFill}
        onPress={tapBackground}
        accessibilityRole="button"
        accessibilityLabel={placing ? `Place ${placing.name}` : 'Garden scene'}
      />

      {items.map((item) => {
        const plant = plantById(item.plant_id);
        const position = pending[item.id] ?? { x: item.x, y: item.y };
        return (
          <SceneItem
            key={item.id}
            item={item}
            plant={plant}
            x={position.x}
            y={position.y}
            base={base}
            sceneWidth={width}
            sceneHeight={height}
            health={health}
            selected={item.id === selectedId}
            accent={palette.primary}
            rotated={rotated}
            placing={placing !== null}
            onSelect={onSelect}
            onMove={handleMove}
          />
        );
      })}

      {items.length === 0 ? (
        <View style={styles.empty} pointerEvents="none">
          <Text style={[styles.emptyText, { color: palette.text }]}>{emptyHint}</Text>
        </View>
      ) : null}
    </View>
  );
}

type ItemProps = {
  item: GardenItem;
  plant: Plant | undefined;
  x: number;
  y: number;
  base: number;
  sceneWidth: number;
  sceneHeight: number;
  health: number;
  selected: boolean;
  accent: string;
  rotated: boolean;
  /** Something is about to be placed: taps go through to the ground. */
  placing: boolean;
  onSelect: (itemId: number | null) => void;
  onMove: (itemId: number, x: number, y: number) => void;
};

const SceneItem = React.memo(function SceneItem({
  item,
  plant,
  x,
  y,
  base,
  sceneWidth,
  sceneHeight,
  health,
  selected,
  accent,
  rotated,
  placing,
  onSelect,
  onMove,
}: ItemProps) {
  const offset = useRef(new Animated.ValueXY({ x: 0, y: 0 })).current;
  const size = base * item.scale;
  // Alternating lean, so a wilting garden sags in both directions rather than
  // looking like it is in a gale.
  const lean = item.id % 2 === 0 ? 1 : -1;
  const box = hitBox(item.plant_id, size, {
    degrees: droopAngle(health, lean),
    hasArtwork: hasArtwork(item.plant_id),
  });
  // An animal's idle loop moves its whole touch box, not just the drawing, so
  // the box can stay tight round it: a hopping sparrow is touched where it is.
  const drift = useAmbientMotion(motionOf(item.plant_id), health);

  /**
   * What the gesture handlers read. They are made once, below, and must stay
   * the same object for the whole drag: a responder made again mid-drag counts
   * the drag from zero, so the item jumps back under a finger that is
   * elsewhere and lands short of it. That happened on every first drag (the
   * touch selects the item, which redraws the screen and handed the item new
   * callbacks) and whenever the garden refreshed during one.
   */
  const latest = useRef({ x, y, sceneWidth, sceneHeight, rotated, onSelect, onMove, id: item.id });
  latest.current = { x, y, sceneWidth, sceneHeight, rotated, onSelect, onMove, id: item.id };
  const dragging = useRef(false);

  const responder = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponder: () => true,
        onMoveShouldSetPanResponder: () => true,
        // Keep the item under the finger: a scrolling parent must not take
        // the gesture over halfway.
        onPanResponderTerminationRequest: () => false,
        onPanResponderGrant: () => {
          dragging.current = true;
          latest.current.onSelect(latest.current.id);
        },
        onPanResponderMove: (_event, gesture) => {
          offset.setValue(sceneDelta(gesture.dx, gesture.dy, latest.current.rotated));
        },
        onPanResponderRelease: (_event, gesture) => {
          dragging.current = false;
          const now = latest.current;
          const moved = sceneDelta(gesture.dx, gesture.dy, now.rotated);
          const nextX = clamp01(now.x + moved.x / now.sceneWidth);
          const nextY = clamp01(now.y + moved.y / now.sceneHeight);
          const isTap = Math.abs(moved.x) < TAP_SLOP && Math.abs(moved.y) < TAP_SLOP;
          // A zero-sized scene would make these infinite, and `JSON.stringify`
          // turns that into `null` without a word. Better to drop the move.
          if (isTap || !Number.isFinite(nextX) || !Number.isFinite(nextY) || (nextX === now.x && nextY === now.y)) {
            offset.setValue({ x: 0, y: 0 });
            return;
          }
          // The offset stays until the item is drawn at its new place (the
          // layout effect below): dropping it now would show the old place for
          // a frame first.
          now.onMove(now.id, nextX, nextY);
        },
        onPanResponderTerminate: () => {
          dragging.current = false;
          offset.setValue({ x: 0, y: 0 });
        },
      }),
    [offset],
  );

  // Drawn at a new place: the drag that brought it there is over.
  useLayoutEffect(() => {
    if (!dragging.current) offset.setValue({ x: 0, y: 0 });
  }, [x, y, offset]);

  if (!plant) return null;

  // Two views, because the drag and the idle loop are driven differently: the
  // drag from JavaScript, the loop by the native driver, and native refuses
  // both on one view. The outer one follows the finger; the inner one hops or
  // sways, and is what is touched.
  return (
    <Animated.View
      pointerEvents="box-none"
      style={[
        styles.item,
        {
          // Only the drawing's own bounds (and a few pixels round them) can
          // be touched, not its whole square: see `art/bounds.ts`.
          left: x * sceneWidth - size / 2 + box.left,
          top: y * sceneHeight - size * FOOT + box.top,
          width: box.width,
          height: box.height,
          // Paint order comes from the server, so what you send to the back
          // stays at the back after a reload.
          zIndex: item.z + 1000,
          transform: offset.getTranslateTransform(),
        },
      ]}
    >
      <Animated.View
        {...responder.panHandlers}
        pointerEvents={placing ? 'none' : 'auto'}
        accessibilityLabel={plant.name}
        testID={`garden-item-${item.id}`}
        style={[styles.fill, DRAGGABLE_WEB, drift]}
      >
        <View
          pointerEvents="none"
          style={[styles.art, { left: -box.left, top: -box.top, width: size, height: size }]}
        >
          <PlantArt plantId={item.plant_id} size={size} health={health} lean={lean} fallbackEmoji={plant.emoji} />
        </View>
        {selected ? (
          <View style={[styles.fill, styles.selection, { borderColor: accent }]} pointerEvents="none" />
        ) : null}
      </Animated.View>
    </Animated.View>
  );
});

const styles = StyleSheet.create({
  scene: {
    borderRadius: radius.lg,
    borderWidth: 1,
    overflow: 'hidden',
    alignSelf: 'center',
    // Its own stacking context: items stack among themselves, and nothing
    // drawn over the scene (a button in its corner) has to outbid them.
    zIndex: 0,
  },
  item: {
    position: 'absolute',
    overflow: 'visible',
  },
  fill: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    overflow: 'visible',
  },
  art: {
    position: 'absolute',
    alignItems: 'center',
    justifyContent: 'center',
  },
  selection: {
    borderWidth: 2,
    borderStyle: 'dashed',
    borderRadius: radius.sm,
  },
  empty: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.xl,
  },
  emptyText: {
    fontSize: 15,
    fontWeight: '600',
    textAlign: 'center',
    opacity: 0.75,
  },
});
