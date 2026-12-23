import React from 'react';
import Svg, { Path } from 'react-native-svg';

/** Drawn on a 24 × 24 grid as strokes, like the other icons. */
const PATHS = {
  exercise: 'M3.5 20.5l1.1-4.6L16.1 4.4a2.4 2.4 0 0 1 3.5 3.5L8.1 19.4ZM14 6.5l3.5 3.5',
  questions: 'M9 9.2a3 3 0 1 1 4.6 2.5c-1 .7-1.6 1.2-1.6 2.5M12 17.5v.1M4 4h16v16H4Z',
  reading: 'M12 6.5C10 5 7 4.5 3.5 5v13c3.500-.5 6.500 0 8.500 1.500 2-1.500 5-2 8.500-1.500V5C17 4.500 14 5 12 6.500ZM12 6.500v13',
  file: 'M6 3.500h8l4.500 4.500v12.500H6ZM14 3.500V8h4.500M9 13h6M9 16.500h6',
  note: 'M4 5h16v11h-9l-4 4v-4H4ZM8 9h8M8 12h5',
  homework: 'M5 4.500h14v15H5ZM8.500 12l2.500 2.500 4.500-5',
  test: 'M6 3.500h12v17H6ZM9 8h6M9 12h6M9 16h3',
  lock: 'M6 11h12v9H6ZM8.500 11V8a3.500 3.500 0 0 1 7 0v3',
  done: 'M5 12.500l4.500 4.500L19 7.500',
  unknown: 'M4 12h.1M12 12h.1M20 12h.1',
} as const;

export type IconName = keyof typeof PATHS;

export default function StepIcon({ name, color, size = 18 }: { name: string; color: string; size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      <Path
        d={PATHS[name as IconName] ?? PATHS.unknown}
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </Svg>
  );
}
