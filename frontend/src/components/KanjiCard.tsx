import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { radius, useTheme } from '../theme';
import type { Rarity } from '../types';
import { useCardFont } from './cardFont';
import { RARITY_COLORS } from './rarity';

type Props = {
  /** What the card shows: the kanji. */
  face: string;
  /** The rarity it is drawn in; `null` for a card not collected yet. */
  rarity: Rarity | null;
  /** Card width; the height follows (a 3:4 card). */
  width?: number;
  /** A small line under the face: a meaning, a count. */
  caption?: string;
};

/**
 * One collectible card. Its frame and wash are its rarity's colour, the same
 * colours a chest's glow uses. A card not collected yet is an outline with the
 * kanji faint inside, so the collection shows what is still missing. The
 * kanji is drawn in its rarity's font, if `config/cardFonts.ts` gives it one.
 */
export default function KanjiCard({ face, rarity, width = 84, caption }: Props) {
  const { palette } = useTheme();
  const fontFamily = useCardFont(rarity);
  const color = rarity ? RARITY_COLORS[rarity] : palette.border;
  const height = Math.round(width * (4 / 3));
  return (
    <View
      style={[
        styles.card,
        {
          width,
          height,
          borderColor: color,
          borderStyle: rarity ? 'solid' : 'dashed',
          // The rarity's colour as a wash (hex with alpha), the surface otherwise.
          backgroundColor: rarity ? `${color}26` : palette.surfaceAlt,
        },
        // react-native-web: a soft glow for collected cards only.
        rarity ? ({ boxShadow: `0 0 ${Math.round(width / 8)}px ${color}55` } as object) : null,
      ]}
    >
      <Text
        style={[
          styles.face,
          { fontSize: Math.round(width * 0.52), color: palette.text, opacity: rarity ? 1 : 0.22 },
          // A card font is drawn in its own weight: bold on top would be faked.
          fontFamily ? { fontFamily, fontWeight: 'normal' } : null,
        ]}
      >
        {face}
      </Text>
      {caption ? (
        <Text
          numberOfLines={1}
          style={[styles.caption, { fontSize: Math.max(10, Math.round(width / 8)), color: palette.textMuted }]}
        >
          {caption}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 2,
    borderRadius: radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
    overflow: 'hidden',
  },
  face: { fontWeight: '600', textAlign: 'center' },
  caption: { textAlign: 'center', marginTop: 2, maxWidth: '100%' },
});
