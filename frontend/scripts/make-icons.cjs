/**
 * Renders every icon of the app from one picture, `assets/icon_kantanji.png`.
 *
 *   npm run icons     # after changing assets/icon_kantanji.png
 *
 * The picture is a bamboo shoot on a transparent background, drawn in two
 * colours: a dark outline and a lighter fill. Its visible part is cut out and
 * fitted into each icon a platform asks for:
 *
 *   assets/icon.png                     1024, opaque: the app icon (iOS rounds it)
 *   assets/android-icon-foreground.png  1024, Android's adaptive icon, inside its safe circle
 *   assets/android-icon-monochrome.png  1024, the outline alone, for Android 13 themed icons
 *   assets/favicon.png                  48, the browser tab (Expo makes favicon.ico of it)
 *   assets/splash-icon.png              1024, transparent, for a splash screen
 *   public/logo192.png, logo512.png     the installed web app's icons, opaque
 *   public/logo512-maskable.png         the same inside the maskable safe circle
 *   assets/brand/bamboo-shape.png       the two layers the app recolours per theme:
 *   assets/brand/bamboo-fill.png        see below
 *
 * The opaque ones sit on the light theme's soft indigo. Android's adaptive
 * icon gets that colour from `app.json` (`adaptiveIcon.backgroundColor`).
 *
 * Recolouring. Every pixel of the picture is some mix of the outline colour O
 * and the fill colour F: `t` says how much fill (0..1). The shape layer is the
 * whole silhouette (the picture's alpha); the fill layer is the same alpha
 * times `t`. Both are white, so the app can tint them: the shape in a theme's
 * outline colour, the fill on top in its fill colour, which gives back
 * `O'(1 - t) + F't` everywhere, the soft edges included (`BrandMark.tsx`,
 * `lib/favicon.ts`). O and F are read from the picture: its two commonest
 * solid colours, the darker one being the outline.
 *
 * Uses `jimp-compact`, which Expo's own tooling already depends on, so
 * nothing new is installed.
 */

const path = require('node:path');
const fs = require('node:fs');
const Jimp = require('jimp-compact');

const ROOT = path.resolve(__dirname, '..');
const SOURCE = path.join(ROOT, 'assets', 'icon_kantanji.png');
/** Behind the bamboo where an icon must be opaque: the light theme's soft indigo. */
const BACKGROUND = 0xeceafdff;
/** An alpha at or under this (of 255) counts as see-through. */
const ALPHA_FLOOR = 8;
/** The recolouring layers are this tall; the logo is drawn at under 100 px. */
const LAYER_HEIGHT = 256;

/** The box round the visible pixels. */
function visibleBox(image) {
  const { width, height, data } = image.bitmap;
  let left = width;
  let top = height;
  let right = -1;
  let bottom = -1;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (data[(y * width + x) * 4 + 3] > ALPHA_FLOOR) {
        left = Math.min(left, x);
        right = Math.max(right, x);
        top = Math.min(top, y);
        bottom = Math.max(bottom, y);
      }
    }
  }
  if (right < 0) throw new Error('the picture has no visible pixels');
  return { x: left, y: top, w: right - left + 1, h: bottom - top + 1 };
}

/** How far the visible pixels reach from the middle of the picture, in pixels. */
function reach(image) {
  const { width, height, data } = image.bitmap;
  const cx = width / 2;
  const cy = height / 2;
  let far = 0;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (data[(y * width + x) * 4 + 3] > ALPHA_FLOOR) {
        far = Math.max(far, Math.hypot(x + 0.5 - cx, y + 0.5 - cy));
      }
    }
  }
  return far;
}

/** The two commonest solid colours, darker first: the outline and the fill. */
function twoColours(image) {
  const counts = new Map();
  const { data } = image.bitmap;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] !== 255) continue;
    const key = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2];
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const [a, b] = [...counts.entries()].sort((x, y) => y[1] - x[1]).map(([key]) => [(key >> 16) & 255, (key >> 8) & 255, key & 255]);
  if (!b) throw new Error('the picture needs two colours: an outline and a fill');
  const light = (c) => 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2];
  return light(a) <= light(b) ? [a, b] : [b, a];
}

const hex = (c) => '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');

/**
 * The art scaled by `scale` and centred on a square of `size`, over
 * `background` (transparent when not given).
 */
function placed(art, size, scale, background = 0x00000000) {
  const canvas = new Jimp(size, size, background);
  const w = Math.max(1, Math.round(art.bitmap.width * scale));
  const h = Math.max(1, Math.round(art.bitmap.height * scale));
  const piece = art.clone().resize(w, h, Jimp.RESIZE_BICUBIC);
  canvas.composite(piece, Math.round((size - w) / 2), Math.round((size - h) / 2));
  return canvas;
}

/** Scale that makes the art's longer side `share` of `size`. */
const fitBox = (art, size, share) => (size * share) / Math.max(art.bitmap.width, art.bitmap.height);

/** Scale that keeps every visible pixel inside a centred circle of radius `share` of `size`. */
const fitCircle = (art, far, size, share) => (size * share) / far;

/** A white image whose alpha is `alphaOf(sourceAlpha, t)` per pixel. */
function layer(art, outline, fill, alphaOf) {
  const out = new Jimp(art.bitmap.width, art.bitmap.height, 0xffffff00);
  const src = art.bitmap.data;
  const dst = out.bitmap.data;
  const d = [fill[0] - outline[0], fill[1] - outline[1], fill[2] - outline[2]];
  const length2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
  for (let i = 0; i < src.length; i += 4) {
    const along = (src[i] - outline[0]) * d[0] + (src[i + 1] - outline[1]) * d[1] + (src[i + 2] - outline[2]) * d[2];
    const t = Math.min(1, Math.max(0, along / length2));
    dst[i] = 255;
    dst[i + 1] = 255;
    dst[i + 2] = 255;
    dst[i + 3] = Math.round(alphaOf(src[i + 3], t));
  }
  return out;
}

/** The largest difference, in colour levels, between the art and its two layers put back together. */
function worstMismatch(art, outline, fill) {
  const src = art.bitmap.data;
  const d = [fill[0] - outline[0], fill[1] - outline[1], fill[2] - outline[2]];
  const length2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
  let worst = 0;
  for (let i = 0; i < src.length; i += 4) {
    if (src[i + 3] <= ALPHA_FLOOR) continue;
    const along = (src[i] - outline[0]) * d[0] + (src[i + 1] - outline[1]) * d[1] + (src[i + 2] - outline[2]) * d[2];
    const t = Math.min(1, Math.max(0, along / length2));
    for (let c = 0; c < 3; c += 1) {
      worst = Math.max(worst, Math.abs(outline[c] + d[c] * t - src[i + c]));
    }
  }
  return Math.round(worst);
}

async function write(image, ...parts) {
  const target = path.join(ROOT, ...parts);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  await image.writeAsync(target);
  console.log(`wrote ${path.relative(ROOT, target).replace(/\\/g, '/')}`);
}

async function main() {
  const source = await Jimp.read(SOURCE);
  const box = visibleBox(source);
  const art = source.clone().crop(box.x, box.y, box.w, box.h);
  const far = reach(art);
  const [outline, fill] = twoColours(art);
  console.log(`source: ${box.w}x${box.h} visible, outline ${hex(outline)}, fill ${hex(fill)}`);

  // Opaque, the bamboo four fifths of the height.
  await write(placed(art, 1024, fitBox(art, 1024, 0.8), BACKGROUND), 'assets', 'icon.png');
  for (const size of [192, 512]) {
    await write(placed(art, size, fitBox(art, size, 0.8), BACKGROUND), 'public', `logo${size}.png`);
  }
  // A maskable icon may be cut to any shape that keeps the middle circle of
  // 80% of its width; Android's adaptive icon keeps a circle of 66 of 108 dp.
  // A little inside both.
  await write(placed(art, 512, fitCircle(art, far, 512, 0.38), BACKGROUND), 'public', 'logo512-maskable.png');
  await write(placed(art, 1024, fitCircle(art, far, 1024, 0.29)), 'assets', 'android-icon-foreground.png');
  const lineArt = layer(art, outline, fill, (alpha, t) => alpha * (1 - t));
  await write(placed(lineArt, 1024, fitCircle(art, far, 1024, 0.29)), 'assets', 'android-icon-monochrome.png');
  // Small and transparent: a tab icon wants every pixel it can get.
  await write(placed(art, 48, fitBox(art, 48, 46 / 48)), 'assets', 'favicon.png');
  await write(placed(art, 1024, fitBox(art, 1024, 0.9)), 'assets', 'splash-icon.png');

  // The recolouring layers, cut to the bamboo with no margin.
  const scale = LAYER_HEIGHT / art.bitmap.height;
  const small = (image) => image.resize(Math.round(art.bitmap.width * scale), LAYER_HEIGHT, Jimp.RESIZE_BICUBIC);
  await write(small(layer(art, outline, fill, (alpha) => alpha)), 'assets', 'brand', 'bamboo-shape.png');
  await write(small(layer(art, outline, fill, (alpha, t) => alpha * t)), 'assets', 'brand', 'bamboo-fill.png');

  const mismatch = worstMismatch(art, outline, fill);
  console.log(`the two layers give back the picture to within ${mismatch} colour levels`);
  if (mismatch > 24) {
    console.warn(
      'warning: the picture is not just two colours mixed, so the recoloured logo will only approximate it',
    );
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
