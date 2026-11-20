import React from 'react';
import Svg, { Path } from 'react-native-svg';

type Props = {
  size?: number;
  color: string;
};

/**
 * Sign out: a door with 出 (to go out) on it, and an arrow leaving through
 * the gap in its edge. Drawn as strokes on a 24 × 24 grid, so it stays crisp
 * at any size and takes the theme's colour. The 出 is a little lighter than
 * the door and the arrow, so the three read apart at 20 px.
 */
export default function SignOutIcon({ size = 22, color }: Props) {
  const stroke = {
    stroke: color,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    fill: 'none',
  };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {/* The door, open on the right where the arrow goes through. */}
      <Path
        d="M16 8V4.5A1.5 1.5 0 0 0 14.5 3h-11A1.5 1.5 0 0 0 2 4.5v15A1.5 1.5 0 0 0 3.5 21h11a1.5 1.5 0 0 0 1.5-1.5V16"
        strokeWidth={1.7}
        {...stroke}
      />
      {/* 出: the middle stroke, the upper box and the lower one. */}
      <Path d="M9 5.6v12.6M5.6 6.8v3.9h6.8V6.8M4.9 13.3v5h8.2v-5" strokeWidth={1.35} {...stroke} />
      {/* The way out. */}
      <Path d="M15 12h7M19.2 9.2 22 12l-2.8 2.8" strokeWidth={1.7} {...stroke} />
    </Svg>
  );
}
