import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  PanResponder,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type GestureResponderEvent,
} from 'react-native';

import { radius, spacing, useTheme } from '../theme';
import type { GardenItem, Ground, Plant } from '../types';
import PlantArt from './art';
import GroundSurface from './art/ground';

/** Pixel size of a scale-1 item, as a fraction of the scene's height. */
const BASE_FRACTION = 0.3;
/** Drawings put their ground line here, so this is where an item "stands". */
const FOOT = 0.86;
/** Movement under this many pixels is a tap, not a drag. */
const TAP_SLOP = 4;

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
  onMove: (itemId: number, x: number, y: number) => void;
  /** Set while the shop has something ready to drop. */
  placing: Plant | null;
  onPlaceAt: (x: number, y: number) => void;
  emptyHint: string;
};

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
}: Props) {
  const { palette, isDark } = useTheme();
  const base = height * BASE_FRACTION;

  /**
   * Where an item has just been dragged to, before the server has confirmed it.
   * Without this the item would snap back to its old position for the length of
   * one round trip every single time it is moved.
   */
  const [pending, setPending] = useState<Record<number, { x: number; y: number }>>({});
  useEffect(() => setPending({}), [items]);

  const handleMove = useCallback(
    (itemId: number, x: number, y: number) => {
      setPending((current) => ({ ...current, [itemId]: { x, y } }));
      onMove(itemId, x, y);
    },
    [onMove],
  );

  const sceneRef = useRef<View>(null);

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
   */
  const tapBackground = (event: GestureResponderEvent) => {
    if (!placing) {
      onSelect(null);
      return;
    }

    const { locationX, locationY, pageX, pageY } = event.nativeEvent;
    // `locationX` is either correct or absent — never wrong — so prefer it.
    if (Number.isFinite(locationX) && Number.isFinite(locationY)) {
      commitPlacement(locationX / width, locationY / height);
      return;
    }

    if (Number.isFinite(pageX) && Number.isFinite(pageY) && sceneRef.current) {
      sceneRef.current.measureInWindow((originX, originY) => {
        const onWeb = Platform.OS === 'web' && typeof window !== 'undefined';
        const scrollX = onWeb ? window.scrollX : 0;
        const scrollY = onWeb ? window.scrollY : 0;
        commitPlacement((pageX - scrollX - originX) / width, (pageY - scrollY - originY) / height);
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
    const clamp = (value: number) =>
      Number.isFinite(value) ? Math.max(0, Math.min(1, value)) : 0.5;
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
        <GroundSurface ground={ground} width={width} height={height} isDark={isDark} health={health} />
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
  onSelect,
  onMove,
}: ItemProps) {
  const offset = useRef(new Animated.ValueXY({ x: 0, y: 0 })).current;
  const size = base * item.scale;

  const responder = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponder: () => true,
        // Only claim the gesture once it is clearly a drag, so a plain tap
        // still reads as "select this".
        onMoveShouldSetPanResponder: (_event, gesture) =>
          Math.abs(gesture.dx) > TAP_SLOP || Math.abs(gesture.dy) > TAP_SLOP,
        onPanResponderGrant: () => onSelect(item.id),
        onPanResponderMove: Animated.event([null, { dx: offset.x, dy: offset.y }], {
          // Mapping from gestureState rules out the native driver.
          useNativeDriver: false,
        }),
        onPanResponderRelease: (_event, gesture) => {
          offset.setValue({ x: 0, y: 0 });
          if (Math.abs(gesture.dx) < TAP_SLOP && Math.abs(gesture.dy) < TAP_SLOP) return;
          const nextX = x + gesture.dx / sceneWidth;
          const nextY = y + gesture.dy / sceneHeight;
          // A zero-sized scene would make these infinite, and `JSON.stringify`
          // turns that into `null` without a word. Better to drop the move.
          if (!Number.isFinite(nextX) || !Number.isFinite(nextY)) return;
          onMove(
            item.id,
            Math.max(0, Math.min(1, nextX)),
            Math.max(0, Math.min(1, nextY)),
          );
        },
        onPanResponderTerminate: () => offset.setValue({ x: 0, y: 0 }),
      }),
    [item.id, x, y, sceneWidth, sceneHeight, offset, onSelect, onMove],
  );

  if (!plant) return null;

  return (
    <Animated.View
      {...responder.panHandlers}
      style={[
        styles.item,
        {
          width: size,
          height: size,
          left: x * sceneWidth - size / 2,
          top: y * sceneHeight - size * FOOT,
          // Paint order comes from the server, so what you send to the back
          // stays at the back after a reload.
          zIndex: item.z + 1000,
          transform: offset.getTranslateTransform(),
        },
      ]}
    >
      {selected ? (
        <View style={[styles.selection, { borderColor: accent }]} pointerEvents="none" />
      ) : null}
      <PlantArt
        plantId={item.plant_id}
        size={size}
        health={health}
        // Alternating lean, so a wilting garden sags in both directions rather
        // than looking like it is in a gale.
        lean={item.id % 2 === 0 ? 1 : -1}
        animate
        fallbackEmoji={plant.emoji}
      />
    </Animated.View>
  );
});

const styles = StyleSheet.create({
  scene: {
    borderRadius: radius.lg,
    borderWidth: 1,
    overflow: 'hidden',
    alignSelf: 'center',
  },
  item: {
    position: 'absolute',
    alignItems: 'center',
    justifyContent: 'center',
  },
  selection: {
    position: 'absolute',
    top: -4,
    left: -4,
    right: -4,
    bottom: -4,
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
