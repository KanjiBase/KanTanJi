import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { radius, spacing, useTheme } from '../../theme';

export type Tile = { label: string; value: string; hint?: string };

/** The headline numbers of a report, a row of quiet tiles that wraps. */
export default function StatTiles({ tiles }: { tiles: Tile[] }) {
  const { palette } = useTheme();
  return (
    <View style={styles.row}>
      {tiles.map((tile) => (
        <View
          key={tile.label}
          style={[styles.tile, { backgroundColor: palette.surface, borderColor: palette.border }]}
          accessible
          accessibilityLabel={`${tile.label}: ${tile.value}${tile.hint ? `, ${tile.hint}` : ''}`}
        >
          <Text style={[styles.label, { color: palette.textMuted }]}>{tile.label}</Text>
          <Text style={[styles.value, { color: palette.text }]}>{tile.value}</Text>
          {tile.hint ? (
            <Text style={[styles.hint, { color: palette.textMuted }]} numberOfLines={2}>
              {tile.hint}
            </Text>
          ) : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  tile: {
    flexGrow: 1,
    flexBasis: 140,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    gap: 2,
  },
  label: { fontSize: 13, fontWeight: '600' },
  value: { fontSize: 28, fontWeight: '700' },
  hint: { fontSize: 12, lineHeight: 17 },
});
