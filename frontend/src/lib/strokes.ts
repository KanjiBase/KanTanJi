/**
 * Whether a drawn line is the stroke that comes next.
 *
 * It is compared with the stroke's median, the line the brush follows, in a
 * square of 1024 (`backend/app/models/strokes.py`). Lenient on purpose: this
 * helps the learner along and marks nothing. Held to `data/stroke-fixtures.json`.
 */

export type Point = readonly [number, number];
export type CharacterStrokes = { strokes: string[]; medians: Point[][] };

export const SQUARE = 1024;
/** The y axis points up, and the square begins this far below the baseline. */
export const BASELINE = 900;

/** How far from its place a stroke may begin or end. */
const OFF_PLACE = 260;
/** How far its shape may stray, as a share of its length, and at least this much. */
const OFF_SHAPE = 0.1;
const OFF_SHAPE_LEAST = 45;
/** How much shorter or longer it may be. */
const SHORTEST = 0.45;
const LONGEST = 2;
const LENGTH_SLACK = 120;
const SAMPLES = 24;

const distance = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

export function lengthOf(line: readonly Point[]): number {
  return line.slice(1).reduce((sum, point, index) => sum + distance(line[index], point), 0);
}

/** The same line as `count` points, evenly apart. */
export function resample(line: readonly Point[], count = SAMPLES): Point[] {
  const step = lengthOf(line) / (count - 1);
  if (!(step > 0)) return Array.from({ length: count }, () => line[0]);
  const points: Point[] = [line[0]];
  let walked = 0;
  for (let index = 1; index < line.length; index += 1) {
    const [from, to] = [line[index - 1], line[index]];
    const piece = distance(from, to);
    while (points.length < count - 1 && walked + piece >= step * points.length) {
      const share = (step * points.length - walked) / piece;
      points.push([from[0] + (to[0] - from[0]) * share, from[1] + (to[1] - from[1]) * share]);
    }
    walked += piece;
  }
  while (points.length < count) points.push(line[line.length - 1]);
  return points;
}

const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;

function centred(line: Point[]): Point[] {
  const [x, y] = [mean(line.map((point) => point[0])), mean(line.map((point) => point[1]))];
  return line.map((point) => [point[0] - x, point[1] - y]);
}

export function isStroke(drawn: readonly Point[], median: readonly Point[]): boolean {
  if (drawn.length < 2) return false;
  const [length, wanted] = [lengthOf(drawn), lengthOf(median)];
  if (length < wanted * SHORTEST || length > wanted * LONGEST + LENGTH_SLACK) return false;
  const [a, b] = [resample(drawn), resample(median)];
  const last = SAMPLES - 1;
  if (distance(a[0], b[0]) > OFF_PLACE || distance(a[last], b[last]) > OFF_PLACE) return false;
  // Drawn backwards, its ends are nearer the wrong way round.
  if (distance(a[0], b[0]) + distance(a[last], b[last]) > distance(a[0], b[last]) + distance(a[last], b[0])) return false;
  const [shape, shapeWanted] = [centred(a), centred(b)];
  const off = mean(shape.map((point, index) => distance(point, shapeWanted[index])));
  return off <= Math.max(OFF_SHAPE_LEAST, wanted * OFF_SHAPE);
}

/** A point of a pad `size` wide, in the square of the strokes. */
export const toSquare = (x: number, y: number, size: number): Point => [(x / size) * SQUARE, BASELINE - (y / size) * SQUARE];
