# Garden pictures

Garden items drawn from PNG files instead of vector drawings.

- **`<item id>.png`** is the picture of the garden item with that id in `data/plants.json`.
  It needs a transparent background. Margins do not matter: the item is placed by its visible
  pixels, centred, as big as fits, standing on its lowest visible one.
- **`<item id>.unhappy.png`**, optional, is shown instead while the garden is neglected.
- A picture with the id of a drawn item replaces the drawing.

After adding, changing or removing a file, run in `frontend/`:

```bash
npm run garden:images
```

It registers the files for the bundler and measures each picture's visible pixels. That
measurement is how the item is touched by the picture rather than by its whole square.
`npm run check:garden-images` (part of `check:offline`) fails when this was forgotten.

How each picture stands and moves (`foot`, `size`, `shadow`, an animal's `motion`) is set in
`src/config/gardenImages.ts`. The item itself, with its name, price and rarity, goes in
`data/plants.json`, as for any other item.
