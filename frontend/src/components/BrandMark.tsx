import React from 'react';
import { Image, StyleSheet, View } from 'react-native';

import { BRAND_ASPECT, BRAND_LAYERS } from '../lib/brandIcon';
import { DEFAULT_THEME, THEMES, useAppTheme } from '../theme';

type Props = {
  /** How tall to draw it; the width follows. */
  height: number;
};

/**
 * The app's logo: the bamboo of the app icon, in the colour theme's two icon
 * colours (`ThemeDefinition.icon`). Two white layers, tinted and stacked: the
 * silhouette in the outline colour, the fill over it.
 *
 * Decorative: whatever it sits in says what it is ("Kantanji").
 */
export default function BrandMark({ height }: Props) {
  const { themeName } = useAppTheme();
  const { outline, fill } = (THEMES[themeName] ?? THEMES[DEFAULT_THEME]).icon;
  // Both layers are given the size outright: on the web an image of a
  // bundled file otherwise takes the file's own size (200 x 256), whatever
  // box it is stretched across.
  const size = { width: Math.round(height * BRAND_ASPECT), height };

  return (
    <View style={size} aria-hidden>
      <Image
        source={BRAND_LAYERS.shape}
        resizeMode="contain"
        style={[styles.layer, size, { tintColor: outline }]}
      />
      <Image
        source={BRAND_LAYERS.fill}
        resizeMode="contain"
        style={[styles.layer, size, { tintColor: fill }]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  layer: { position: 'absolute', top: 0, left: 0 },
});
