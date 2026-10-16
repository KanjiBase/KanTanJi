import React from 'react';
import Svg, { Circle, Defs, Ellipse, LinearGradient, Path, Rect, Stop } from 'react-native-svg';

import type { Ground } from '../../types';

/**
 * The surface the scene sits on.
 *
 * One drawing for the whole scene, not a tile each: ground texture should not
 * line up with anything, because there is no longer a grid for it to line up
 * with. Everything is placed deterministically from a `fract(sin)` hash of its
 * index, so the speckles stay put between renders instead of shimmering every
 * time an item is dragged.
 *
 * Health drains the colour here too, but through the palette rather than the
 * SVG filter the plants use — grass going brown is a different, slower thing
 * than a leaf curling, and it reads better hand-tuned.
 */

type Tone = {
  top: string;
  bottom: string;
  fleck: string;
  detail: string;
};

const SURFACES: Record<Ground, { light: Tone; dark: Tone }> = {
  dirt: {
    light: { top: '#b98f66', bottom: '#8f6a48', fleck: '#6f5236', detail: '#cda981' },
    dark: { top: '#4b3b2d', bottom: '#33281e', fleck: '#1d1811', detail: '#5d4a38' },
  },
  grass: {
    light: { top: '#7fb355', bottom: '#4e8438', fleck: '#3c6a2b', detail: '#9ccb6d' },
    dark: { top: '#33502b', bottom: '#21361d', fleck: '#172611', detail: '#436634' },
  },
  moss: {
    light: { top: '#86a86a', bottom: '#5d7f4c', fleck: '#46633a', detail: '#a6c489' },
    dark: { top: '#36472f', bottom: '#243121', fleck: '#182114', detail: '#475c3c' },
  },
  sand: {
    light: { top: '#e3d5b0', bottom: '#c9b68c', fleck: '#a8946a', detail: '#f1e7cb' },
    dark: { top: '#564c37', bottom: '#3b3426', fleck: '#2a2419', detail: '#6a5f46' },
  },
};

/** Stable pseudo-random: no state, same answer every render. */
function noise(index: number, salt: number): number {
  const value = Math.sin(index * 127.1 + salt * 311.7) * 43758.5453;
  return value - Math.floor(value);
}

type Props = {
  ground: Ground;
  width: number;
  height: number;
  isDark: boolean;
  /** 0–1 from the server. Below 1 the surface dries out along with the plants. */
  health: number;
};

/** Blends a colour toward dry straw as health falls. */
function drain(hex: string, health: number): string {
  const amount = (1 - Math.max(0, Math.min(1, health))) * 0.7;
  if (amount <= 0) return hex;

  const to = { r: 0x9a, g: 0x87, b: 0x5c };
  const mix = (channel: number, target: number) =>
    Math.round(channel + (target - channel) * amount);

  const value = parseInt(hex.slice(1), 16);
  const r = mix((value >> 16) & 0xff, to.r);
  const g = mix((value >> 8) & 0xff, to.g);
  const b = mix(value & 0xff, to.b);
  return `#${((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1)}`;
}

function GroundSurface({ ground, width, height, isDark, health }: Props) {
  const base = SURFACES[ground][isDark ? 'dark' : 'light'];
  const tone = {
    top: drain(base.top, health),
    bottom: drain(base.bottom, health),
    fleck: drain(base.fleck, health),
    detail: drain(base.detail, health),
  };

  const detail: React.ReactElement[] = [];

  if (ground === 'grass' || ground === 'moss') {
    // Tufts: short strokes, denser toward the bottom where the scene is nearer.
    const count = ground === 'grass' ? 90 : 70;
    for (let i = 0; i < count; i += 1) {
      const x = noise(i, 1) * width;
      const y = height * (0.18 + noise(i, 2) * 0.82);
      const h = (ground === 'grass' ? 7 : 4) * (0.6 + noise(i, 3) * 0.8);
      const lean = (noise(i, 4) - 0.5) * 5;
      detail.push(
        <Path
          key={`tuft-${i}`}
          d={`M${x} ${y} Q${x + lean} ${y - h * 0.6} ${x + lean * 1.6} ${y - h}`}
          stroke={noise(i, 5) > 0.6 ? tone.detail : tone.fleck}
          strokeWidth={ground === 'grass' ? 1.6 : 2.2}
          strokeLinecap="round"
          fill="none"
          opacity={0.55}
        />,
      );
    }
  } else if (ground === 'sand') {
    // Raked lines, the karesansui look, following the width of the scene.
    for (let i = 0; i < 9; i += 1) {
      const y = height * (0.12 + i * 0.1);
      detail.push(
        <Path
          key={`rake-${i}`}
          d={`M0 ${y} Q${width * 0.5} ${y - height * 0.035} ${width} ${y}`}
          stroke={tone.fleck}
          strokeWidth={1.6}
          fill="none"
          opacity={0.3}
        />,
      );
    }
  } else {
    // Dirt: clods and furrows rather than anything growing.
    for (let i = 0; i < 46; i += 1) {
      detail.push(
        <Ellipse
          key={`clod-${i}`}
          cx={noise(i, 6) * width}
          cy={noise(i, 7) * height}
          rx={2 + noise(i, 8) * 4}
          ry={1 + noise(i, 9) * 2}
          fill={noise(i, 10) > 0.5 ? tone.detail : tone.fleck}
          opacity={0.3}
        />,
      );
    }
  }

  // Grit, on every surface.
  const flecks = Array.from({ length: 60 }, (_, i) => (
    <Circle
      key={`fleck-${i}`}
      cx={noise(i, 11) * width}
      cy={noise(i, 12) * height}
      r={0.7 + noise(i, 13) * 1.1}
      fill={tone.fleck}
      opacity={0.14 + noise(i, 14) * 0.12}
    />
  ));

  // SVG ids are document-global on web, and react-native-svg renders inline.
  // A fixed id here meant four grounds drawn side by side all picked up
  // whichever gradient was defined first — they came out identically brown.
  const fadeId = `groundFade-${ground}-${isDark ? 'd' : 'l'}-${Math.round(health * 20)}`;

  return (
    <Svg width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
      <Defs>
        {/* Darker at the top, so the scene reads as receding into the distance. */}
        <LinearGradient id={fadeId} x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0" stopColor={tone.bottom} />
          <Stop offset="0.45" stopColor={tone.top} />
          <Stop offset="1" stopColor={tone.top} />
        </LinearGradient>
      </Defs>

      <Rect x={0} y={0} width={width} height={height} fill={`url(#${fadeId})`} />
      {flecks}
      {detail}
    </Svg>
  );
}

export default React.memo(GroundSurface);
