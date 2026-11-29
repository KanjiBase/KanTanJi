import React from 'react';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

export type GardenIconName =
  | 'expand'
  | 'close'
  | 'turn'
  | 'add'
  | 'smaller'
  | 'bigger'
  | 'front'
  | 'back'
  | 'remove';

/**
 * The icons of the garden's full-screen toolbar, drawn on a 24-unit grid with
 * round strokes, like the pencil (`PencilIcon.tsx`). Each button using one also
 * carries a spoken label, so the icon is never the only way to tell them apart.
 */
export default function GardenIcon({
  name,
  size = 22,
  color,
}: {
  name: GardenIconName;
  size?: number;
  color: string;
}) {
  const stroke = { stroke: color, strokeWidth: 1.9, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, fill: 'none' };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === 'expand' ? <Path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" {...stroke} /> : null}
      {name === 'close' ? <Path d="M6 6l12 12M18 6L6 18" {...stroke} /> : null}
      {name === 'turn' ? (
        <>
          {/* A phone on its side, and the arrow that turns it. */}
          <Rect x={3} y={10} width={15} height={10} rx={2} {...stroke} />
          <Path d="M9 5.5a7 7 0 0 1 10.5 4.5M19.5 10l1.6-2.6M19.5 10l-2.9-1" {...stroke} />
        </>
      ) : null}
      {name === 'add' ? (
        <>
          <Rect x={3.5} y={3.5} width={17} height={17} rx={4} {...stroke} />
          <Path d="M12 8v8M8 12h8" {...stroke} />
        </>
      ) : null}
      {name === 'smaller' || name === 'bigger' ? (
        <>
          <Circle cx={10.5} cy={10.5} r={6.5} {...stroke} />
          <Path d={name === 'bigger' ? 'M15.5 15.5L20 20M8 10.5h5M10.5 8v5' : 'M15.5 15.5L20 20M8 10.5h5'} {...stroke} />
        </>
      ) : null}
      {name === 'front' ? <Path d="M12 18V6M7 11l5-5 5 5M5 21h14" {...stroke} /> : null}
      {name === 'back' ? <Path d="M12 6v12M7 13l5 5 5-5M5 3h14" {...stroke} /> : null}
      {name === 'remove' ? <Path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13M10 11v5.5M14 11v5.5" {...stroke} /> : null}
    </Svg>
  );
}
