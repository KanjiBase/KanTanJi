import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useScript } from '../context/ScriptContext';
import { radius, useTheme } from '../theme';
import type { AnalyzedToken } from '../types';

type Props = {
  token: AnalyzedToken;
  revealed: boolean;
  onPress: () => void;
  fontSize: number;
};

/**
 * One annotated chunk of analysed text.
 *
 * The furigana is hidden until the reader asks for it: the space above the
 * word is reserved either way, so revealing a reading never reflows the
 * paragraph and moves the words the reader is looking at.
 */
export default function FuriganaToken({ token, revealed, onPress, fontSize }: Props) {
  const { palette } = useTheme();
  const { write } = useScript();
  const rubySize = Math.max(10, Math.round(fontSize * 0.42));
  const rubyLine = rubySize + 4;

  if (!token.known) {
    // Not in the library, so there is no reading to offer.
    return (
      <View style={styles.token}>
        <View style={{ height: rubyLine }} />
        <Text style={[styles.surface, { fontSize, color: palette.textMuted }]}>
          {token.surface}
        </Text>
        <View style={[styles.underline, { backgroundColor: palette.border }]} />
      </View>
    );
  }

  const found = token.segments.length ? token.segments : [{ text: token.surface, ruby: token.reading }];
  // A word as the learner chose to see it; a kanji on its own has only a guess at its reading.
  const segments = token.kind === 'word' ? write(found) : found;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ expanded: revealed }}
      accessibilityLabel={
        revealed
          ? `${token.surface}, read ${token.reading ?? 'unknown'}`
          : `${token.surface}, tap to show the reading`
      }
      onPress={onPress}
      style={({ hovered }: any) => [
        styles.token,
        {
          backgroundColor: revealed
            ? palette.primarySoft
            : hovered
              ? palette.surfaceAlt
              : 'transparent',
        },
      ]}
    >
      <View style={styles.row}>
        {segments.map((segment, index) => (
          <View key={index} style={styles.segment}>
            <Text
              style={[
                styles.ruby,
                {
                  fontSize: rubySize,
                  lineHeight: rubyLine,
                  color: palette.primary,
                  // Reserve the line whether or not the reading is showing.
                  opacity: revealed && segment.ruby ? 1 : 0,
                },
              ]}
              numberOfLines={1}
            >
              {segment.ruby ?? ' '}
            </Text>
            <Text style={[styles.surface, { fontSize, color: palette.text }]}>{segment.text}</Text>
          </View>
        ))}
      </View>
      <View
        style={[
          styles.underline,
          { backgroundColor: revealed ? palette.primary : palette.border },
        ]}
      />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  token: {
    alignItems: 'center',
    borderRadius: radius.sm,
    paddingHorizontal: 1,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'flex-end',
  },
  segment: {
    alignItems: 'center',
  },
  ruby: {
    fontWeight: '600',
  },
  surface: {
    fontWeight: '500',
  },
  underline: {
    height: 2,
    width: '100%',
    borderRadius: 1,
    marginTop: 1,
  },
});
