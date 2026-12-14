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
 *
 * There is deliberately **no dark variant**. The garden is a picture of a place
 * in daylight, and the drawings placed on it (`plants.tsx` and friends) have
 * always used fixed colours — a ground that dimmed with the app theme while the
 * trees on it did not made the scene look lit from two different worlds.
 */

type Tone = {
  top: string;
  bottom: string;
  fleck: string;
  detail: string;
};

const SURFACES: Record<Ground, Tone> = {
  dirt: { top: '#b98f66', bottom: '#8f6a48', fleck: '#6f5236', detail: '#cda981' },
  grass: { top: '#7fb355', bottom: '#4e8438', fleck: '#3c6a2b', detail: '#9ccb6d' },
  moss: { top: '#86a86a', bottom: '#5d7f4c', fleck: '#46633a', detail: '#a6c489' },
  // Paler and less yellow than beach sand: the raked gravel of a karesansui.
  sand: { top: '#e8dfc9', bottom: '#cdc1a2', fleck: '#9c8d6c', detail: '#f8f3e6' },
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

/** A small dot, as a path segment, so a thousand of them can share one `<Path>`. */
function dot(x: number, y: number, r: number): string {
  return `M${(x - r).toFixed(1)} ${y.toFixed(1)}a${r.toFixed(2)} ${r.toFixed(2)} 0 1 0 ${(2 * r).toFixed(2)} 0a${r.toFixed(2)} ${r.toFixed(2)} 0 1 0 ${(-2 * r).toFixed(2)} 0`;
}

/**
 * Raked gravel, the karesansui way.
 *
 * Each groove is two lines: the shadow in the furrow, and the lit edge of the
 * ridge just below it. That pair is what gives gravel relief; one faint line
 * per groove, which is what this first was, read as ruled paper. The grooves
 * crowd together and flatten toward the top, the far side of the scene, and
 * run in a slow wave whose phase drifts from one groove to the next, so the
 * bed ripples the way raked water does instead of repeating one arc.
 *
 * Every groove and every grain goes into a handful of paths, one per tone and
 * depth band: a separate element each would be a few hundred SVG nodes, which
 * costs more on native than the picture is worth.
 */
function RakedGravel({ width, height, tone }: { width: number; height: number; tone: Tone }) {
  // Strokes thicken on a big scene, so the grooves keep their weight.
  const k = Math.max(1, height / 320);
  // Groove spacing in pixels, at the far edge and at the near one.
  const far = Math.max(5.5, height * 0.017);
  const near = Math.max(9, height * 0.034);
  const wavelength = width * 0.85;
  const segments = Math.max(16, Math.round(width / 22));

  // Three depth bands, far to near, each with its own stroke weight.
  const bands = [
    { shadow: '', light: '', width: 0.8, shade: 0.26, glint: 0.5 },
    { shadow: '', light: '', width: 1.1, shade: 0.32, glint: 0.62 },
    { shadow: '', light: '', width: 1.4, shade: 0.38, glint: 0.72 },
  ];

  let y = far * 0.6;
  for (let row = 0; y < height + near; row += 1) {
    const depth = Math.min(1, y / height);
    const band = bands[Math.min(2, Math.floor(depth * 3))];
    const amplitude = height * (0.005 + 0.014 * depth);
    const phase = row * 0.23;
    const ridge = (0.9 + depth * 1.3) * k;
    for (let s = 0; s <= segments; s += 1) {
      const x = (width * s) / segments;
      const groove = y + amplitude * Math.sin((2 * Math.PI * x) / wavelength + phase);
      const move = s === 0 ? 'M' : 'L';
      band.shadow += `${move}${x.toFixed(1)} ${groove.toFixed(1)}`;
      band.light += `${move}${x.toFixed(1)} ${(groove + ridge).toFixed(1)}`;
    }
    y += far + (near - far) * depth;
  }

  // Fine grain in two tones, smaller in the distance.
  const grains = Math.round((width * height) / 900);
  let dark = '';
  let pale = '';
  for (let i = 0; i < grains; i += 1) {
    const gx = noise(i, 21) * width;
    const gy = noise(i, 22) * height;
    const r = (0.35 + noise(i, 23) * 0.55) * (0.6 + (0.7 * gy) / height) * k;
    if (noise(i, 24) > 0.45) dark += dot(gx, gy, r);
    else pale += dot(gx, gy, r);
  }

  return (
    <>
      <Path d={dark} fill={tone.fleck} opacity={0.32} />
      <Path d={pale} fill={tone.detail} opacity={0.85} />
      {bands.map((band, index) => (
        <React.Fragment key={`band-${index}`}>
          <Path
            d={band.light}
            stroke={tone.detail}
            strokeWidth={band.width * k}
            strokeLinecap="round"
            fill="none"
            opacity={band.glint}
          />
          <Path
            d={band.shadow}
            stroke={tone.fleck}
            strokeWidth={band.width * k}
            strokeLinecap="round"
            fill="none"
            opacity={band.shade}
          />
        </React.Fragment>
      ))}
    </>
  );
}

function GroundSurface({ ground, width, height, health }: Props) {
  const base = SURFACES[ground];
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
    detail.push(<RakedGravel key="raked" width={width} height={height} tone={tone} />);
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
  const fadeId = `groundFade-${ground}-${Math.round(health * 20)}`;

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
      {/* Raked gravel brings its own grain; the coarse grit would sit on it like dirt. */}
      {ground === 'sand' ? null : flecks}
      {detail}
    </Svg>
  );
}

export default React.memo(GroundSurface);
