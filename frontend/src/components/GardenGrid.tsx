import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { radius, useTheme } from '../theme';
import type { GardenTile, Plant } from '../types';

const GAP = 4;
const MAX_TILE = 62;

type Props = {
  size: number;
  tiles: GardenTile[];
  /** Width available for the whole board, used to size the tiles. */
  availableWidth: number;
  plantById: (plantId: string) => Plant | undefined;
  onPressTile: (x: number, y: number, tile: GardenTile | null) => void;
  /** Highlights where the currently selected plant would go. */
  highlight?: boolean;
};

/** The garden board: a square grid of tiles, each holding at most one plant. */
export default function GardenGrid({
  size,
  tiles,
  availableWidth,
  plantById,
  onPressTile,
  highlight = false,
}: Props) {
  const { palette, isDark } = useTheme();

  const tileSize = Math.max(
    28,
    Math.min(MAX_TILE, Math.floor((availableWidth - GAP * (size - 1)) / size)),
  );

  const byPosition = new Map(tiles.map((tile) => [`${tile.x},${tile.y}`, tile]));
  const rows = Array.from({ length: size }, (_, y) => y);
  const columns = Array.from({ length: size }, (_, x) => x);

  return (
    <View
      style={[
        styles.board,
        {
          backgroundColor: isDark ? palette.surfaceAlt : '#e8efe4',
          borderColor: palette.border,
        },
      ]}
    >
      {rows.map((y) => (
        <View key={y} style={styles.row}>
          {columns.map((x) => {
            const tile = byPosition.get(`${x},${y}`) ?? null;
            const plant = tile ? plantById(tile.plant_id) : undefined;
            return (
              <Pressable
                key={x}
                accessibilityRole="button"
                accessibilityLabel={
                  plant ? `${plant.name} at column ${x + 1}, row ${y + 1}` : `Empty tile ${x + 1}, ${y + 1}`
                }
                onPress={() => onPressTile(x, y, tile)}
                style={({ pressed, hovered }: any) => [
                  styles.tile,
                  {
                    width: tileSize,
                    height: tileSize,
                    backgroundColor: tile
                      ? isDark
                        ? palette.surface
                        : '#ffffff'
                      : isDark
                        ? palette.background
                        : '#f3f7f0',
                    borderColor:
                      hovered && highlight && !tile ? palette.primary : palette.border,
                    opacity: pressed ? 0.75 : 1,
                  },
                ]}
              >
                {plant ? (
                  <Text style={{ fontSize: Math.round(tileSize * 0.55) }}>{plant.emoji}</Text>
                ) : null}
              </Pressable>
            );
          })}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  board: {
    alignSelf: 'center',
    padding: GAP * 2,
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: GAP,
  },
  row: {
    flexDirection: 'row',
    gap: GAP,
  },
  tile: {
    borderWidth: 1,
    borderRadius: radius.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
