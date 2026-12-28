import { Canvas, Circle, Path, Picture, Rect, Skia, createPicture } from '@shopify/react-native-skia';
import React, { useEffect, useMemo } from 'react';
import { Easing, useDerivedValue, useSharedValue, withTiming } from 'react-native-reanimated';

import { PATH, pathPoint, type Run } from './logic';
import { TICK_MS } from './ticks';

export type BoardColors = {
  ground: string;
  path: string;
  archer: string;
  mage: string;
  enemy: string;
  lead: string;
  ring: string;
};

type Props = {
  run: Run;
  /** Raised whenever the run changes in place, so the board reads it again. */
  version: number;
  width: number;
  height: number;
  colors: BoardColors;
  leadId: number | null;
  /** The tower that just fired, for a flash. */
  firing: 'archer' | 'mage' | null;
};

/** Where the towers stand, in fractions of the board: beside the path's bends. */
export const TOWERS = { archer: { x: 0.5, y: 0.34 }, mage: { x: 0.5, y: 0.66 } } as const;

/**
 * The board, drawn with Skia. The enemies move on the UI thread: the screen
 * advances the game's clock every `TICK_MS` and the board glides to it, so
 * thirty enemies cost one picture a frame, not thirty React renders.
 */
export default function TowerBoard({ run, version, width, height, colors, leadId, firing }: Props) {
  const clock = useSharedValue(run.clock);
  const enemies = useSharedValue<{ id: number; spawnAt: number; speed: number }[]>([]);
  const lead = useSharedValue<number>(-1);

  useEffect(() => {
    clock.value = withTiming(run.clock, { duration: TICK_MS, easing: Easing.linear });
  }, [run.clock, clock]);
  useEffect(() => {
    enemies.value = run.enemies
      .filter((enemy) => enemy.state === 'walking' || enemy.state === 'waiting')
      .map(({ id, spawnAt, speed }) => ({ id, spawnAt, speed }));
    lead.value = leadId ?? -1;
    // `version` stands for changes made to the run in place.
  }, [version, run, leadId, enemies, lead]);

  const radius = Math.max(6, Math.min(width, height) * 0.03);
  const path = useMemo(() => {
    const drawn = Skia.PathBuilder.Make();
    PATH.forEach((point, index) => {
      if (index === 0) drawn.moveTo(point.x * width, point.y * height);
      else drawn.lineTo(point.x * width, point.y * height);
    });
    return drawn.build();
  }, [width, height]);

  const picture = useDerivedValue(() =>
    createPicture((canvas) => {
      const body = Skia.Paint();
      body.setColor(Skia.Color(colors.enemy));
      const leader = Skia.Paint();
      leader.setColor(Skia.Color(colors.lead));
      const ring = Skia.Paint();
      ring.setColor(Skia.Color(colors.ring));
      ring.setStyle(1);
      ring.setStrokeWidth(2);
      for (const enemy of enemies.value) {
        const travelled = ((clock.value - enemy.spawnAt) / 1000) * enemy.speed;
        if (travelled < 0) continue;
        const at = pathPoint(travelled);
        const isLead = enemy.id === lead.value;
        canvas.drawCircle(at.x * width, at.y * height, radius, isLead ? leader : body);
        canvas.drawCircle(at.x * width, at.y * height, radius + 3, ring);
      }
    }),
  );

  const tower = (which: 'archer' | 'mage') => (
    <>
      <Circle
        cx={TOWERS[which].x * width}
        cy={TOWERS[which].y * height}
        r={radius * (firing === which ? 2.4 : 1.8)}
        color={which === 'archer' ? colors.archer : colors.mage}
      />
    </>
  );

  return (
    <Canvas style={{ width, height }}>
      <Rect x={0} y={0} width={width} height={height} color={colors.ground} />
      <Path path={path} color={colors.path} style="stroke" strokeWidth={radius * 2.6} strokeJoin="round" />
      {tower('archer')}
      {tower('mage')}
      <Picture picture={picture} />
    </Canvas>
  );
}
