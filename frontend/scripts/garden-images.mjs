/**
 * Registers the garden items drawn from PNG files.
 *
 *     npm run garden:images            write src/components/art/pictures.generated.ts
 *     npm run check:garden-images      fail if that file is out of date
 *
 * Every `assets/garden/<id>.png` becomes the picture of the garden item `<id>`
 * (the id in `data/plants.json`). An optional `<id>.unhappy.png` is shown
 * instead while the garden is neglected, the way the drawn animals look sad.
 *
 * The app needs three things from each file that it cannot learn the same way
 * on every platform at run time: a static `require` for the bundler, the
 * image's size, and where its visible pixels are. The last one is what lets an
 * item be touched by its picture rather than by its whole square, as the drawn
 * items are (`art/bounds.ts`). So they are read here, once, and written out.
 *
 * Reads PNG files itself (signature, chunks, inflate, unfilter) so it needs no
 * package: 8- and 16-bit greyscale, RGB, palette, grey+alpha and RGBA. An
 * interlaced file, rare from image editors, counts as visible everywhere.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { inflateSync } from 'node:zlib';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DIR = path.join(ROOT, 'assets', 'garden');
const OUT = path.join(ROOT, 'src', 'components', 'art', 'pictures.generated.ts');
/** An alpha at or under this (of 255) counts as see-through: soft edges of nothing. */
const ALPHA_FLOOR = 8;
const NAME = /^([a-z0-9_]+?)(\.unhappy)?\.png$/i;

function fail(message) {
  console.error(`garden:images: ${message}`);
  process.exit(1);
}

/** Size and the box round the visible pixels, `[left, top, right, bottom)` in pixels. */
export function readPng(buffer) {
  const signature = [137, 80, 78, 71, 13, 10, 26, 10];
  if (!signature.every((byte, i) => buffer[i] === byte)) throw new Error('not a PNG file');
  let width = 0;
  let height = 0;
  let depth = 0;
  let type = 0;
  let interlace = 0;
  let transparency = null;
  const data = [];
  for (let at = 8; at < buffer.length; ) {
    const length = buffer.readUInt32BE(at);
    const kind = buffer.toString('latin1', at + 4, at + 8);
    const body = buffer.subarray(at + 8, at + 8 + length);
    if (kind === 'IHDR') {
      width = body.readUInt32BE(0);
      height = body.readUInt32BE(4);
      depth = body[8];
      type = body[9];
      interlace = body[12];
    } else if (kind === 'tRNS') transparency = body;
    else if (kind === 'IDAT') data.push(body);
    else if (kind === 'IEND') break;
    at += 12 + length;
  }
  const whole = { width, height, opaque: [0, 0, width, height] };
  const channels = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 }[type];
  if (!width || !height || channels === undefined) throw new Error('unsupported PNG header');
  const hasAlpha = type === 4 || type === 6 || transparency !== null;
  if (!hasAlpha || interlace) return whole;

  const bits = channels * depth;
  const step = Math.max(1, bits >> 3); // bytes back to "the pixel on the left", for the filters
  const stride = Math.ceil((width * bits) / 8);
  const raw = inflateSync(Buffer.concat(data));
  let previous = Buffer.alloc(stride);
  let left = width;
  let top = height;
  let right = -1;
  let bottom = -1;

  const sample = (row, index, size) => {
    // One channel value as 0–255, for a sample of `size` bits at sample number `index`.
    if (size === 8) return row[index];
    if (size === 16) return row[index * 2];
    const perByte = 8 / size;
    const byte = row[Math.floor(index / perByte)];
    const shift = 8 - size * ((index % perByte) + 1);
    const value = (byte >> shift) & ((1 << size) - 1);
    return Math.round((value * 255) / ((1 << size) - 1));
  };
  const rawSample = (row, index, size) => {
    if (size === 16) return row.readUInt16BE(index * 2);
    if (size === 8) return row[index];
    const perByte = 8 / size;
    return (row[Math.floor(index / perByte)] >> (8 - size * ((index % perByte) + 1))) & ((1 << size) - 1);
  };
  const alphaAt = (row, x) => {
    if (type === 6) return sample(row, x * 4 + 3, depth);
    if (type === 4) return sample(row, x * 2 + 1, depth);
    if (type === 3) {
      const index = rawSample(row, x, depth);
      return index < transparency.length ? transparency[index] : 255;
    }
    if (type === 0) return rawSample(row, x, depth) === transparency.readUInt16BE(0) ? 0 : 255;
    // RGB with one colour keyed out.
    const key = [0, 1, 2].map((c) => transparency.readUInt16BE(c * 2));
    return key.every((value, c) => rawSample(row, x * 3 + c, depth) === value) ? 0 : 255;
  };

  for (let y = 0; y < height; y += 1) {
    const offset = y * (stride + 1);
    const filter = raw[offset];
    const row = Buffer.from(raw.subarray(offset + 1, offset + 1 + stride));
    for (let i = 0; i < stride; i += 1) {
      const a = i >= step ? row[i - step] : 0;
      const b = previous[i];
      const c = i >= step ? previous[i - step] : 0;
      if (filter === 1) row[i] = (row[i] + a) & 255;
      else if (filter === 2) row[i] = (row[i] + b) & 255;
      else if (filter === 3) row[i] = (row[i] + ((a + b) >> 1)) & 255;
      else if (filter === 4) {
        const p = a + b - c;
        const pa = Math.abs(p - a);
        const pb = Math.abs(p - b);
        const pc = Math.abs(p - c);
        row[i] = (row[i] + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c)) & 255;
      }
    }
    for (let x = 0; x < width; x += 1) {
      if (alphaAt(row, x) > ALPHA_FLOOR) {
        if (x < left) left = x;
        if (x > right) right = x;
        if (y < top) top = y;
        bottom = y;
      }
    }
    previous = row;
  }
  if (right < 0) return whole; // nothing visible at all: treat it as one block
  return { width, height, opaque: [left, top, right + 1, bottom + 1] };
}

function generate() {
  const files = fs.existsSync(DIR) ? fs.readdirSync(DIR).filter((name) => /\.png$/i.test(name)).sort() : [];
  const items = new Map();
  for (const file of files) {
    const match = NAME.exec(file);
    if (!match) {
      console.warn(`garden:images: skipped ${file}: name it <item id>.png or <item id>.unhappy.png`);
      continue;
    }
    const [, id, unhappy] = match;
    let picture;
    try {
      picture = readPng(fs.readFileSync(path.join(DIR, file)));
    } catch (error) {
      fail(`${file}: ${error.message}`);
    }
    const entry = items.get(id.toLowerCase()) ?? {};
    entry[unhappy ? 'unhappy' : 'main'] = { file, ...picture };
    items.set(id.toLowerCase(), entry);
  }

  const lines = [
    '// Generated by `npm run garden:images` from `assets/garden/`. Do not edit it:',
    '// add or change a PNG there and run it again. See `scripts/garden-images.mjs`.',
    "import type { GardenPictures } from './pictures';",
    '',
    'export const PICTURES: GardenPictures = {',
  ];
  const picture = (p, indent) =>
    [
      `${indent}source: require('../../../assets/garden/${p.file}'),`,
      `${indent}width: ${p.width},`,
      `${indent}height: ${p.height},`,
      `${indent}opaque: [${p.opaque.join(', ')}],`,
    ].join('\n');
  for (const [id, entry] of [...items.entries()].sort(([a], [b]) => a.localeCompare(b))) {
    if (!entry.main) {
      console.warn(`garden:images: skipped ${entry.unhappy.file}: there is no ${id}.png for it to stand in for`);
      continue;
    }
    lines.push(`  ${id}: {`, picture(entry.main, '    '));
    if (entry.unhappy) lines.push('    unhappy: {', picture(entry.unhappy, '      '), '    },');
    lines.push('  },');
  }
  lines.push('};', '');
  return { text: lines.join('\n'), count: [...items.values()].filter((entry) => entry.main).length };
}

function main() {
  const { text, count } = generate();
  if (process.argv.includes('--check')) {
    const current = fs.existsSync(OUT) ? fs.readFileSync(OUT, 'utf8').replace(/\r\n/g, '\n') : '';
    if (current !== text) fail('src/components/art/pictures.generated.ts is out of date: run `npm run garden:images`');
    console.log(`garden pictures up to date (${count})`);
  } else {
    fs.writeFileSync(OUT, text);
    console.log(`wrote ${path.relative(ROOT, OUT)}: ${count} picture(s)`);
  }
}

// Run as a script; imported (to test `readPng`), do nothing.
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
