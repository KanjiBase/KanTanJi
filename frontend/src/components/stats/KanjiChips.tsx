import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../../theme';

type Props = { kanji: string[]; tone: 'danger' | 'success'; onSelect?: (kanji: string) => void };

/** A few kanji that stand out, as tinted tiles. */
export default function KanjiChips({ kanji, tone, onSelect }: Props) {
  const { palette } = useTheme();
  return (
    <View style={styles.chips}>
      {kanji.map((char) => (
        <Pressable
          key={char}
          accessibilityRole={onSelect ? 'button' : undefined}
          disabled={!onSelect}
          onPress={() => onSelect?.(char)}
          style={({ hovered }: any) => [
            styles.chip,
            {
              backgroundColor: tone === 'danger' ? palette.dangerSoft : palette.successSoft,
              borderColor: hovered && onSelect ? palette.textMuted : 'transparent',
            },
          ]}
        >
          <Text style={[styles.text, { color: palette.text }]}>{char}</Text>
        </Pressable>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: { minWidth: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: radius.md, borderWidth: 2 },
  text: { fontSize: 24, fontWeight: '600' },
});
