/**
 * Renders the garden artwork to one SVG sheet so you can look at it.
 *
 *   npm run art:preview            # writes frontend/art-preview.svg
 *   npm run art:preview -- out.svg
 *
 * Open the result in a browser. Every drawing appears twice, once over light
 * soil and once over dark, next to the field texture in both modes.
 *
 * It renders the **real components** — there is no second copy of the path data
 * to keep in step — by pointing Node at react-native-svg's web build and
 * react-native-web and handing the tree to `react-dom/server`. Tuning a drawing
 * without being able to see it is how the maple first came out looking like a
 * mushroom and the rock garden like a cat.
 *
 * Caveat: the Babel plugins below are transitive dependencies of Expo rather
 * than ones this project declares. That is fine for a developer tool you run by
 * hand, but if an Expo upgrade ever removes them, this script is the thing that
 * breaks, not the app.
 */
const fs = require('fs');
const path = require('path');
const Module = require('module');
const babel = require('@babel/core');

const FRONTEND = path.resolve(__dirname, '..');
const ART = path.join(FRONTEND, 'src', 'components', 'art');

// --- module resolution: stand in for the bundler ---------------------------
const resolveFilename = Module._resolveFilename;
Module._resolveFilename = function (request, parent, isMain, options) {
  if (request === 'react-native') {
    request = 'react-native-web/dist/cjs/index.js';
  } else if (request === 'react-native-svg') {
    request = 'react-native-svg/lib/commonjs/ReactNativeSVG.web.js';
  }
  const resolved = resolveFilename.call(this, request, parent, isMain, options);
  // react-native-svg ships `foo.js` (native) beside `foo.web.js` and relies on
  // the bundler preferring the platform file. Node does not, so do it here.
  if (resolved.includes(`react-native-svg${path.sep}lib`) && resolved.endsWith('.js')) {
    const web = resolved.replace(/\.js$/, '.web.js');
    if (fs.existsSync(web)) return web;
  }
  return resolved;
};

// --- compile the .tsx art files --------------------------------------------
function compile(module_, filename) {
  const { code } = babel.transformSync(fs.readFileSync(filename, 'utf8'), {
    filename,
    babelrc: false,
    configFile: false,
    presets: [[require.resolve('@babel/preset-typescript'), { isTSX: true, allExtensions: true }]],
    plugins: [
      [require.resolve('@babel/plugin-transform-react-jsx'), { runtime: 'automatic' }],
      require.resolve('@babel/plugin-transform-modules-commonjs'),
    ],
  });
  module_._compile(code, filename);
}
require.extensions['.tsx'] = compile;
require.extensions['.ts'] = compile;

const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const RNSvg = require('react-native-svg');
const Svg = RNSvg.default;
const { Defs, FeColorMatrix, Filter, G } = RNSvg;

const plants = require(path.join(ART, 'plants.tsx'));
const water = require(path.join(ART, 'water.tsx'));
const decor = require(path.join(ART, 'decor.tsx'));
const animals = require(path.join(ART, 'animals.tsx'));
const GroundSurface = require(path.join(ART, 'ground.tsx')).default;
const { drainMatrix, droopAngle } = require(path.join(ART, 'shared.tsx'));

const DRAWINGS = [
  ['bamboo_shoot', plants.BambooShoot],
  ['moss', plants.MossPatch],
  ['iris', plants.Iris],
  ['pine', plants.Pine],
  ['maple', plants.Maple],
  ['sakura', plants.Sakura],
  ['pond', water.Pond],
  ['lotus', water.Lotus],
  ['stone', decor.Stone],
  ['lantern', decor.Lantern],
  ['kadomatsu', decor.Kadomatsu],
  ['torii', decor.Torii],
  ['sparrow', animals.Sparrow],
  ['frog', animals.Frog],
  ['dragonfly', animals.Dragonfly],
  ['koi', animals.Koi],
  ['cat', animals.Cat],
  ['deer', animals.Deer],
];

/** The health levels the care mechanic puts the garden through. */
const HEALTH_STEPS = [
  ['thriving (1.0)', 1],
  ['recovering (0.63)', 0.63],
  ['wilting (0.5)', 0.5],
  ['wilted (0.2)', 0.2],
];

const GROUNDS = ['dirt', 'grass', 'moss', 'sand'];

/** Strip the outer <svg> wrapper so the markup can be nested in a <g>. */
function inner(markup) {
  return markup.replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '');
}

/**
 * One drawing, optionally run through the same wilt treatment the app applies.
 * Kept in step with `art/index.tsx` by calling the very same helpers.
 */
function draw(Component, health = 1, lean = 1) {
  const drained = health < 0.995;
  const angle = droopAngle(health, lean);
  const id = `wilt${Math.round(health * 20)}`;

  const children = [
    drained
      ? React.createElement(
          Defs,
          { key: 'defs' },
          React.createElement(
            Filter,
            { id },
            React.createElement(FeColorMatrix, { type: 'matrix', values: drainMatrix(health) }),
          ),
        )
      : null,
    React.createElement(
      G,
      {
        key: 'art',
        filter: drained ? `url(#${id})` : undefined,
        transform: angle ? `rotate(${angle.toFixed(2)}, 50, 86)` : undefined,
      },
      React.createElement(Component, { unhappy: health < 0.6 }),
    ),
  ];

  return inner(
    renderToStaticMarkup(
      React.createElement(Svg, { width: 100, height: 100, viewBox: '0 0 100 100' }, children),
    ),
  );
}

const CELL = 118;
const COLS = 9;
const SOIL = '#7fb355';
const PAGE = '#f2efe8';
const INK = '#2a2420';

const catalogueRows = Math.ceil(DRAWINGS.length / COLS);
const catalogueHeight = catalogueRows * (CELL + 22) + 34;
const wiltHeight = HEALTH_STEPS.length * (CELL + 22) + 34;
const groundW = 230;
const groundH = 150;

const width = COLS * CELL + 24;
const height = catalogueHeight + wiltHeight + groundH + 110;

const parts = [
  `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
  `<rect width="${width}" height="${height}" fill="${PAGE}"/>`,
];

function label(x, y, text, fill = INK, size = 13) {
  parts.push(
    `<text x="${x}" y="${y}" font-family="sans-serif" font-size="${size}" fill="${fill}">${text}</text>`,
  );
}

// --- every drawing, healthy -------------------------------------------------
label(14, 20, 'the catalogue');
DRAWINGS.forEach(([name, Component], index) => {
  const cx = 12 + (index % COLS) * CELL;
  const cy = 30 + Math.floor(index / COLS) * (CELL + 22);
  parts.push(`<rect x="${cx}" y="${cy}" width="${CELL - 12}" height="${CELL - 12}" rx="6" fill="${SOIL}"/>`);
  parts.push(`<g transform="translate(${cx + 3}, ${cy + 3})">${draw(Component)}</g>`);
  label(cx, cy + CELL + 2, name, INK, 10);
});

// --- the same things as the garden is neglected -----------------------------
const WILT_SAMPLE = DRAWINGS.filter(([name]) =>
  ['pine', 'maple', 'sakura', 'iris', 'moss', 'sparrow', 'frog', 'cat', 'deer'].includes(name),
);
let y = catalogueHeight + 14;
label(14, y, 'the care mechanic — the same scene as practice stops');
HEALTH_STEPS.forEach(([stage, health], row) => {
  const top = y + 14 + row * (CELL + 22);
  label(14, top + 12, stage, INK, 11);
  WILT_SAMPLE.forEach(([name, Component], index) => {
    const cx = 120 + index * (CELL - 10);
    parts.push(
      `<rect x="${cx}" y="${top}" width="${CELL - 20}" height="${CELL - 20}" rx="6" fill="${SOIL}"/>`,
    );
    parts.push(
      `<g transform="translate(${cx - 1}, ${top - 1})">${draw(Component, health, index % 2 ? -1 : 1)}</g>`,
    );
  });
});

// --- the four grounds -------------------------------------------------------
y = catalogueHeight + wiltHeight + 20;
label(14, y, 'grounds — healthy, then the same four neglected');
[1, 0.3].forEach((health, band) => {
  GROUNDS.forEach((ground, index) => {
    const markup = inner(
      renderToStaticMarkup(
        React.createElement(GroundSurface, {
          ground,
          width: groundW,
          height: groundH / 2 - 6,
          isDark: false,
          health,
        }),
      ),
    );
    const gx = 14 + index * (groundW + 12);
    const gy = y + 10 + band * (groundH / 2 + 4);
    parts.push(
      `<g transform="translate(${gx}, ${gy})"><svg width="${groundW}" height="${groundH / 2 - 6}" ` +
        `viewBox="0 0 ${groundW} ${groundH / 2 - 6}">${markup}</svg></g>`,
    );
    if (band === 0) label(gx + 4, gy + 14, ground, '#ffffff', 11);
  });
});

parts.push('</svg>');

const out = path.resolve(process.argv[2] || path.join(FRONTEND, 'art-preview.svg'));
fs.writeFileSync(out, parts.join('\n'), 'utf8');
console.log(`wrote ${out} — open it in a browser`);
