import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { LEVELS, type Level } from '../lib/memory';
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
  /** How firmly its kanji is known (`lib/memory.ts`); a seal from step 1, gold at the top. */
  level?: Level;
  /** A second line under the caption, shown on a mastered card: its readings. */
  detail?: string;
};

/** The top memory step: the card turns gold and shows its readings. */
export const MASTERED: Level = LEVELS[LEVELS.length - 1];
const GOLD = '#F5B301';
const SEAL = '#C8102E';

/**
 * One collectible card. Its frame and wash are its rarity's colour, the same
 * colours a chest's glow uses. A card not collected yet is an outline with the
 * kanji faint inside, so the collection shows what is still missing. The
 * kanji is drawn in its rarity's font, if `config/cardFonts.ts` gives it one.
 */
export default function KanjiCard({ face, rarity, width = 84, caption, level = 0, detail }: Props) {
  const { palette } = useTheme();
  const fontFamily = useCardFont(rarity);
  const color = rarity ? RARITY_COLORS[rarity] : palette.border;
  const height = Math.round(width * (4 / 3));
  const mastered = level >= MASTERED;
  const seal = Math.max(14, Math.round(width / 5));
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
        // react-native-web: a soft glow for collected cards only; gold for a mastered one.
        rarity ? ({ boxShadow: `0 0 ${Math.round(width / 8)}px ${color}55` } as object) : null,
        mastered && rarity
          ? ({ boxShadow: `0 0 ${Math.round(width / 8)}px ${color}55, inset 0 0 0 2px ${GOLD}, 0 0 ${Math.round(width / 5)}px ${GOLD}88` } as object)
          : null,
      ]}
    >
      {level > 0 ? (
        <View
          accessible={false}
          style={[
            styles.seal,
            {
              width: seal,
              height: seal,
              borderRadius: seal / 2,
              borderColor: mastered ? GOLD : SEAL,
              // Fills in step by step: a faint ring at first, a full stamp at the top.
              backgroundColor: mastered ? GOLD : `${SEAL}${['00', '55', '99', 'DD'][level] ?? 'DD'}`,
            },
          ]}
        >
          <Text style={[styles.sealText, { fontSize: Math.round(seal * 0.6), color: level > 1 ? '#FFFFFF' : SEAL }]}>
            {mastered ? '極' : '知'}
          </Text>
        </View>
      ) : null}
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
      {mastered && detail ? (
        <Text
          numberOfLines={1}
          style={[styles.caption, { fontSize: Math.max(9, Math.round(width / 10)), color: palette.textMuted }]}
        >
          {detail}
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
  seal: {
    position: 'absolute',
    top: 3,
    left: 3,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sealText: { fontWeight: '700' },
});
