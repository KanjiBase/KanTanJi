/**
 * Renders the web app's install icons from the app icon.
 *
 * A browser only offers to install a site whose manifest lists a 192 px and a
 * 512 px icon, so these are cut from `assets/icon.png` (1024 px) into
 * `public/`, which Expo copies into the web build as-is. Uses `jimp-compact`,
 * which Expo's own tooling already depends on, so nothing new is installed.
 *
 *   npm run pwa:icons     # only needed when assets/icon.png changes
 */

const path = require('node:path');
const Jimp = require('jimp-compact');

const ROOT = path.resolve(__dirname, '..');

async function main() {
  const source = await Jimp.read(path.join(ROOT, 'assets', 'icon.png'));
  for (const size of [192, 512]) {
    const target = path.join(ROOT, 'public', `logo${size}.png`);
    await source.clone().resize(size, size).writeAsync(target);
    console.log(`wrote ${path.relative(ROOT, target)}`);
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
