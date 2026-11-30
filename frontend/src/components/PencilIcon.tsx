import React from 'react';
import Svg, { Path } from 'react-native-svg';

type Props = {
  size?: number;
  color: string;
};

/**
 * A pencil, writing towards the bottom left. Drawn as strokes on a 24 × 24
 * grid like the other icons, so it stays crisp at any size and takes the
 * theme's colour.
 */
export default function PencilIcon({ size = 18, color }: Props) {
  const stroke = {
    stroke: color,
    strokeWidth: 1.8,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    fill: 'none',
  };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {/* The body, from the point to the rounded end. */}
      <Path d="M3.5 20.5l1.1-4.6L16.1 4.4a2.4 2.4 0 0 1 3.5 3.5L8.1 19.4Z" {...stroke} />
      {/* Where the wood is sharpened, and the band below the end. */}
      <Path d="M4.6 15.9l3.5 3.5M14 6.5l3.5 3.5" {...stroke} />
    </Svg>
  );
}
