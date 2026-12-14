import { Asset } from 'expo-asset';
import { useEffect } from 'react';
import { Platform } from 'react-native';

/**
 * The app icon in two white layers, written by `npm run icons`
 * (scripts/make-icons.cjs): the whole silhouette, and the fill alone. Tinted
 * and stacked, the silhouette in an outline colour and the fill over it, they
 * draw the bamboo in any two colours, soft edges included. That is how the
 * logo and the browser tab follow the colour theme.
 */
export const BRAND_LAYERS = {
  shape: require('../../assets/brand/bamboo-shape.png') as number,
  fill: require('../../assets/brand/bamboo-fill.png') as number,
};

const shapeAsset = Asset.fromModule(BRAND_LAYERS.shape);

/** Width over height of the bamboo: the layers are cut to it with no margin. */
export const BRAND_ASPECT =
  shapeAsset.width && shapeAsset.height ? shapeAsset.width / shapeAsset.height : 200 / 256;

export type IconColours = { outline: string; fill: string };

/** The tab icon is drawn this big; browsers show it at 16 to 32 px. */
const FAVICON_SIZE = 64;
const FAVICON_ID = 'kantanji-favicon';

/** Finished tab icons by colour pair, so switching back is instant. */
const drawn = new Map<string, Promise<string>>();

function loadImage(module: number): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new window.Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('could not load an icon layer'));
    image.src = Asset.fromModule(module).uri;
  });
}

/** One layer on a canvas of its own: its alpha kept, its white turned into `colour`. */
function tinted(image: HTMLImageElement, colour: string, width: number, height: number): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('no 2D canvas');
  context.drawImage(image, 0, 0, width, height);
  context.globalCompositeOperation = 'source-in';
  context.fillStyle = colour;
  context.fillRect(0, 0, width, height);
  return canvas;
}

async function drawFavicon({ outline, fill }: IconColours): Promise<string> {
  const [shape, fillLayer] = await Promise.all([loadImage(BRAND_LAYERS.shape), loadImage(BRAND_LAYERS.fill)]);
  // Fitted into the square and centred: the bamboo is taller than it is wide.
  const scale = FAVICON_SIZE / Math.max(shape.naturalWidth, shape.naturalHeight);
  const width = Math.round(shape.naturalWidth * scale);
  const height = Math.round(shape.naturalHeight * scale);
  const x = Math.round((FAVICON_SIZE - width) / 2);
  const y = Math.round((FAVICON_SIZE - height) / 2);
  const canvas = document.createElement('canvas');
  canvas.width = FAVICON_SIZE;
  canvas.height = FAVICON_SIZE;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('no 2D canvas');
  context.drawImage(tinted(shape, outline, width, height), x, y);
  context.drawImage(tinted(fillLayer, fill, width, height), x, y);
  return canvas.toDataURL('image/png');
}

/** Puts `href` in the tab: a fresh `<link>` each time, which Safari needs to notice. */
function showFavicon(href: string): void {
  document.querySelectorAll('link[rel~="icon"]').forEach((link) => link.remove());
  const link = document.createElement('link');
  link.id = FAVICON_ID;
  link.rel = 'icon';
  link.type = 'image/png';
  link.href = href;
  document.head.appendChild(link);
}

/**
 * Web only: the browser tab shows the bamboo in the theme's icon colours.
 *
 * Until it is drawn the page's own `favicon.ico` shows: the indigo one, made
 * by Expo from assets/favicon.png. If drawing fails, that one simply stays.
 * The installed app's icon cannot follow: the browser takes it from the
 * manifest once, at install.
 */
export function useThemeFavicon({ outline, fill }: IconColours): void {
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const key = `${outline} ${fill}`;
    let promise = drawn.get(key);
    if (!promise) {
      promise = drawFavicon({ outline, fill });
      drawn.set(key, promise);
      // A failure is not remembered: the next theme change tries again.
      promise.catch(() => drawn.delete(key));
    }
    let current = true;
    promise
      .then((href) => {
        if (current) showFavicon(href);
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [outline, fill]);
}
