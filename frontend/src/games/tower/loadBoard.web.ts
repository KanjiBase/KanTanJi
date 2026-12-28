import { LoadSkiaWeb } from '@shopify/react-native-skia/lib/module/web';

import type TowerBoard from './TowerBoard';

/**
 * In a browser Skia draws with CanvasKit, a WebAssembly file of about 8 MB
 * served beside the app (`scripts/copy-canvaskit.mjs`). It is fetched the
 * first time the game opens, not with the app, and kept by the service worker
 * after that. Skia's own module may be loaded only once it is there.
 */
export async function loadBoard(): Promise<typeof TowerBoard> {
  await LoadSkiaWeb({ locateFile: (file: string) => `/${file}` });
  return (await import('./TowerBoard')).default;
}
