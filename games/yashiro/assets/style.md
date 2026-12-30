# Yashiro art style

Ink and paper: flat colour shapes with one ink outline, lit from the upper left, on washi.
Cohesion comes from a few hard rules, all enforced by `src/ink.py`. Draw new art with those
primitives, not by hand, and it will match.

## Palette

| Name | Hex | Used for |
| --- | --- | --- |
| indigo night | `#1f2a44` | night ground, shadows, dark robes, ground shadows (22 % opacity) |
| washi | `#f3ead8` | paper, background, light fur |
| vermilion | `#d8432e` | torii, shrine wood, oni, accents that matter |
| bamboo | `#5f8f3e` | foliage, kappa, day ground |
| gold | `#e0b341` | spirit, light, rewards, trims on tier 3 |
| ink | `#22201d` | every outline, hair, details |
| sakura | `#f2b8c6` | blossom, cheeks, healing |
| frost | `#9fd3e6` | spirits, ice, shields |

Every other colour is a mix of two of these (`ink.mix`): `STONE` (washi + ink), `WOOD`
(vermilion + ink), `BRONZE`, `SLATE` (roof tiles), `STRAW`, `SKIN`, `OCHRE`, `PAPER`. Never
pick a free hex value; add a named mix to `ink.py` instead.

## Line

- Outline: **5 px** of ink at the sprite's native size (`LINE`). Inner details: **3 px**
  (`DETAIL`), thin rope and string 1.5–2.5 px.
- Scaled parts keep the on-screen width: draw inside `Svg.at(..., s)`, which divides widths
  by the scale. A boss drawn at 1.35× has the same line as a kappa.
- Round joins and caps everywhere. No gradients on solid shapes; gradients only for glows.
- Spirits (hitodama, foxfire, the spirit icon) are outlined in indigo instead of ink: they
  are light, not matter.

## Light

- One light, upper left. `Svg.solid` gives each shape a shaded rim on the lower right (the
  fill pulled 32 % toward indigo, `shade`) and, with `lit=`, a thin highlight on the upper
  left (`light`, the fill pulled 50 % toward washi). Rim width scales with the shape: 2–3 px
  for small parts, 4–6 px for bodies and roofs.
- Shadows are toward indigo, never black. Every standing thing has a soft indigo ground
  ellipse under it (`Svg.shadow`): a radial fade, densest under the thing and gone past its rim,
  so it sits on any ground without a hard edge.
- Glows (`Svg.glow`) only for magic and light sources: lanterns, talismans, the sun, foxfire.

## Shapes and faces

- Chunky, readable silhouettes that work at 50 % on a phone: one big shape per thing, few
  small ones. If it does not read at 64 px tall, simplify it.
- Towers are seen at about 0.55 (110–140 px tall), so the person carries the tower: figures are
  drawn at 1.3× (`towers.FIG`), buildings stay low, and a tier is told apart by one big shape (a
  banner, a ring, a roof), not by details. Judge them on page 3 of the showcase.
- People are chibi (head about a third of the height) and share one face: two oval ink eyes
  and sakura cheeks. Yokai get personality from the eyes (big white eyes with a pupil and a
  catch light, `_eye`), never from fine lines.
- Japanese motifs are drawn as shapes, never as text in an SVG: shide zigzags, mon crests,
  tomoe, pentagram. Text belongs to the fonts; UI art leaves room for it (the exceptions are the
  A–D answer badges, drawn as strokes, the logo, and the kanji embroidered on omamori or brushed
  on talismans: outlines taken from the brush font by `title.glyphs`, since the shelf shows them
  big and the blessing is what the charm is).

## Sizes and anchors

| Kind | Canvas | Anchor (ground point) |
| --- | --- | --- |
| tower, ruins | 192 × 256 | (96, 236) |
| pad | 192 × 140 | (96, 84) |
| small yokai | 128 × 128, 6 frames, hurt, death | (64, 118) |
| boss (oni, tsuchigumo, jorogumo) | 224 × 224, 6 frames, hurt, death | (112, 212) |
| nurikabe (a wall, not a boss) | 160 × 160, 6 frames, hurt, death | (80, 150) |
| rokurokubi strike | 256 × 256, 5 frames | (64, 246) |
| tower attack | the tower's canvas, 4 frames: wind-up, release, follow-through, settle | (96, 236) |
| tower idle | the tower's canvas, 4 frames, frame 0 = the still sprite | (96, 236) |
| upgrade card | 256 × 352 | centre |
| title background | 1920 × 1080 | top left |
| props, shrine pieces | varies | bottom centre, 10 px up |
| flat ground pieces (ice, flight marker) | varies | centre |
| swaying prop | the prop's canvas, 4 frames, frame 0 = the still prop | the prop's |
| icons | 96 × 96 (HUD pips and damage types 64 × 64) | centre |
| charms | 256 × 320, large for the shelf | (128, 300), the base |
| charm shelf | 1600 × 1000 | top left; boards in the manifest |
| title parallax layers | 2400 × 1080 (the middle 1920 is the composition) | top left |

Place a sprite with `centered = false` and `offset = -Assets.anchor(id)`. Yokai face right;
flip them for leftward paths. Walk cycles loop over 6 frames; speed is the manifest's `fps`.
Animations are one phase `t` (0..1) through the drawing function, so the last frame meets the
first; idle motion is small (breathing about 2 px, a banner swaying 4 px).

A yokai's hurt frame leans back from the hit with its eyes squeezed shut; its death sprite leans
further with its eyes closed and has no shadow or glow, for the dissolve shader.

Every yokai kind names its shield centre and radius in `yokai.SHIELD` (in its drawing space): the
middle of the body and a radius that takes in the silhouette, so the rings sit around the body,
not at a fixed height. Tails, foxfire and blades may poke out; the head and torso may not. Check
a new kind with `tests/assets/test_art_additions.gd` and on page 7 of the showcase.

A tower's attack leans the figure back, then in (`towers.LEAN`), and draws the shot over
everything: archers loose a gold-trailed arrow up and to the right, onmyoji flash a seal, monks
ring the ground, miko scatter light. Effects must read at 0.55, so they are bold and few.

## Ground and paper

- Grounds are seamless 1024 px tiles (`src/world.py`): soft-banded noise in close tones, a broad
  tone drift, and drifts of decals (stones, tufts, fallen and bamboo leaves) whose colours are the
  ground's own tone pulled toward a palette colour. Sprites stay the loudest thing on screen: keep
  ground contrast low.
- Paths are 512 px horizontal strips for a `Line2D` in tile mode: trodden earth (or flagstones)
  that fades out through a band of packed earth into a ragged edge with stray pebbles. No ink
  line on a path edge.
- Light for the night map is soft gradients, never shapes: `light.point` (white, for
  `PointLight2D`), `light.lantern` (an additive halo), `map.fog` (white mist that tiles both ways).
- The `washi` shader lies over the whole board at low strength; do not bake paper texture into
  sprites.
- Water is a seamless tile that also loops in time (`places.water`): two noise fields mixed by
  the cosine and sine of the frame's phase, banded like the grounds, with glints that come and go.
  Weather overlays (`weather.rain`, `weather.snow`) are white on clear, tiling both ways.

## Time of day and weather

Light is set per map with one `CanvasModulate`, never baked into the art: sprites stay in the
palette and the tint does the rest. Keep spirits, glows and lantern halos unshaded so they shine
through it.

| Mood | CanvasModulate | Notes |
| --- | --- | --- |
| day | none | the washi overlay only |
| dusk | `#e8b8a0` | warm; long shadows read through the tint. Lanterns may be lit at 0.6 energy |
| night | `#5a6894` | lantern lights (`PointLight2D`, `#ffcf7a`, energy 1.3) and fog |
| festival night | `#6a6aa0` | warmer than plain night: lights on every lantern, fireworks flash the modulate up to `#c8c0e0` for 0.3 s |
| snow | `#dfe8f2` | a cool lift; during a blizzard tween toward `#c8d4e4` and lay `weather.snow` over |
| Rashomon | `#8a8a9a` | grey and flat; `weather.rain` at 50 % alpha, crows and dead trees in silhouette |

Pick a tint between two rows by mixing them; do not push saturation, or the vermilion of the
towers and the gold of rewards stop being the loudest colours on the board.

## Effects

- Particle textures are near-white so the particle's colour ramp tints them (additive blend
  for light: hits, lightning, frost, gold); ink effects use plain ink with normal blend.
- Particles are `CPUParticles2D` only (web and the Compatibility renderer).

## Adding art

1. Draw it in the matching `src/*.py` module with the `ink.py` primitives and add its id to
   that module's `build()`.
2. `python games/yashiro/assets/src/build.py <module>`, then `src/credits.py` (a new module goes
   into `build.py`'s list of parts).
3. `godot --headless --path games/yashiro --import`, run the tests, and look at it in
   `scenes/dev/art_showcase.tscn` next to the rest before calling it done.
