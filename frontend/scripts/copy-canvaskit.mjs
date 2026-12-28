/**
 * Puts CanvasKit, the WebAssembly Skia draws with in a browser, beside the web
 * app (`public/`, which Expo serves and exports as it is). Run before the web
 * app starts or is built; the file comes from node_modules and is not kept in git.
 */
import { copyFileSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const source = join(dirname(require.resolve('canvaskit-wasm/package.json')), 'bin', 'full', 'canvaskit.wasm');
const target = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'canvaskit.wasm');
mkdirSync(dirname(target), { recursive: true });
copyFileSync(source, target);
console.log(`canvaskit.wasm -> ${target}`);
