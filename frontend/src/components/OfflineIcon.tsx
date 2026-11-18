import React from 'react';
import Svg, { Circle, Path } from 'react-native-svg';

type Props = {
  size?: number;
  color: string;
  /** The colour behind the icon: the slash is cut out of the waves with it. */
  gap: string;
};

/**
 * Offline: Wi-Fi waves struck through, rising from bottom left to top right.
 * The slash runs through a halo of the background colour, so it reads apart
 * from the waves it crosses even at 20 px.
 */
export default function OfflineIcon({ size = 20, color, gap }: Props) {
  const stroke = { strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, fill: 'none' };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {/* The waves, from the outermost in, and the dot they spread from. */}
      <Path
        d="M2.8 10.3A12 12 0 0 1 21.2 10.3M5.9 12.9A8 8 0 0 1 18.1 12.9M8.9 15.4A4 4 0 0 1 15.1 15.4"
        stroke={color}
        strokeWidth={1.8}
        {...stroke}
      />
      <Circle cx={12} cy={18.6} r={1.6} fill={color} />
      {/* The strike: its halo first, then the line. */}
      <Path d="M4.5 21 19.5 3" stroke={gap} strokeWidth={5} {...stroke} />
      <Path d="M4.5 21 19.5 3" stroke={color} strokeWidth={1.9} {...stroke} />
    </Svg>
  );
}
