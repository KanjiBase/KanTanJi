import React, { useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import BambooBadge, { BambooIcon } from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import GardenGrid from '../components/GardenGrid';
import Screen from '../components/Screen';
import { useGarden } from '../context/GardenContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { CONTENT_MAX_WIDTH, radius, spacing, useTheme } from '../theme';
import type { GardenTile, Plant } from '../types';

/** What a tap on the board does. */
type Tool = { kind: 'plant'; plantId: string } | { kind: 'dig' } | null;

/** i18n keys for the shop's category headings. */
const CATEGORY_KEYS = {
  plants: 'garden.categoryPlants',
  water: 'garden.categoryWater',
  decor: 'garden.categoryDecor',
} as const;

export default function GardenScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { width, isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { garden, shop, isLoading, error, bamboo, plantById, plant, clear, dismissError } =
    useGarden();

  const [tool, setTool] = useState<Tool>(null);
  const [note, setNote] = useState<string | null>(null);

  const grouped = useMemo(() => {
    const groups = new Map<string, Plant[]>();
    for (const item of shop) {
      const list = groups.get(item.category) ?? [];
      list.push(item);
      groups.set(item.category, list);
    }
    return [...groups.entries()];
  }, [shop]);

  if (isLoading && !garden) {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={palette.primary} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('garden.opening')}</Text>
        </View>
      </Screen>
    );
  }

  if (!garden) {
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.gap}>
            <Text style={[styles.heading, { color: palette.text }]}>{t('garden.closed')}</Text>
            <Banner tone="error">{error ?? t('garden.loadFailed')}</Banner>
            <Button label={t('common.backHome')} variant="secondary" onPress={() => navigate('home')} />
          </View>
        </Card>
      </Screen>
    );
  }

  const handleTilePress = async (x: number, y: number, tile: GardenTile | null) => {
    setNote(null);
    dismissError();

    if (tool?.kind === 'dig') {
      if (!tile) {
        setNote(t('garden.tileEmpty'));
        return;
      }
      await clear(x, y);
      return;
    }

    if (tool?.kind === 'plant') {
      await plant(x, y, tool.plantId);
      return;
    }

    if (tile) {
      const existing = plantById(tile.plant_id);
      setNote(
        existing
          ? t('garden.tileInfo', { emoji: existing.emoji, name: existing.name, nameJa: existing.name_ja })
          : t('garden.tileUnknown'),
      );
    } else {
      setNote(t('garden.pickPlant'));
    }
  };

  const boardWidth = Math.min(width - spacing.lg * 2, CONTENT_MAX_WIDTH, 560) - spacing.xl * 2;

  return (
    <Screen>
      <View style={[styles.header, isWide && styles.headerWide]}>
        <View style={styles.titleBlock}>
          <Text style={[styles.title, { color: palette.text }]}>{t('garden.title')}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('garden.subtitle')}
          </Text>
        </View>
        <BambooBadge amount={bamboo} size="large" />
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {note ? <Banner>{note}</Banner> : null}

      <Card>
        <View style={styles.gap}>
          <GardenGrid
            size={garden.size}
            tiles={garden.tiles}
            availableWidth={boardWidth}
            plantById={plantById}
            onPressTile={handleTilePress}
            highlight={tool?.kind === 'plant'}
          />
          <Text style={[styles.mutedCenter, { color: palette.textMuted }]}>
            {tool?.kind === 'plant'
              ? t('garden.tapToPlant', { name: plantById(tool.plantId)?.name ?? '' })
              : tool?.kind === 'dig'
                ? t('garden.tapToDig')
                : t('garden.tilesPlanted', { planted: garden.tiles.length, total: garden.size * garden.size })}
          </Text>
        </View>
      </Card>

      <View style={styles.shopHeader}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('garden.shop')}</Text>
        <Pressable
          accessibilityRole="button"
          onPress={() => setTool((current) => (current?.kind === 'dig' ? null : { kind: 'dig' }))}
          style={[
            styles.tool,
            {
              backgroundColor: tool?.kind === 'dig' ? palette.primarySoft : palette.surface,
              borderColor: tool?.kind === 'dig' ? palette.primary : palette.border,
            },
          ]}
        >
          <Text style={styles.toolEmoji}>🧹</Text>
          <Text
            style={[
              styles.toolLabel,
              { color: tool?.kind === 'dig' ? palette.primary : palette.textMuted },
            ]}
          >
            {t('garden.digUp')}
          </Text>
        </Pressable>
      </View>

      {grouped.map(([category, plants]) => (
        <View key={category} style={styles.categoryBlock}>
          <Text style={[styles.categoryTitle, { color: palette.textMuted }]}>
            {category in CATEGORY_KEYS ? t(CATEGORY_KEYS[category as keyof typeof CATEGORY_KEYS]) : category}
          </Text>
          <View style={styles.shopGrid}>
            {plants.map((item) => {
              const selected = tool?.kind === 'plant' && tool.plantId === item.id;
              const affordable = bamboo >= item.cost;
              return (
                <Pressable
                  key={item.id}
                  accessibilityRole="button"
                  accessibilityState={{ selected, disabled: !affordable }}
                  onPress={() => {
                    setNote(null);
                    setTool(selected ? null : { kind: 'plant', plantId: item.id });
                  }}
                  style={({ hovered }: any) => [
                    styles.plantCard,
                    {
                      backgroundColor: selected ? palette.primarySoft : palette.surface,
                      borderColor: selected
                        ? palette.primary
                        : hovered
                          ? palette.textMuted
                          : palette.border,
                      opacity: affordable ? 1 : 0.5,
                    },
                  ]}
                >
                  <Text style={styles.plantEmoji}>{item.emoji}</Text>
                  <View style={styles.plantText}>
                    <Text style={[styles.plantName, { color: palette.text }]} numberOfLines={1}>
                      {item.name}
                    </Text>
                    <Text style={[styles.plantJa, { color: palette.textMuted }]} numberOfLines={1}>
                      {item.name_ja}
                    </Text>
                  </View>
                  <View style={styles.price}>
                    <BambooIcon size={14} />
                    <Text
                      style={[
                        styles.priceText,
                        { color: affordable ? palette.text : palette.danger },
                      ]}
                    >
                      {item.cost}
                    </Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
      ))}

      <Card>
        <View style={styles.gap}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('garden.needMore')}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('garden.needMoreBody')}
          </Text>
          {/* The deck list, not a session: practice always starts from a deck
              the learner picked rather than from whichever one came first. */}
          <Button label={t('garden.practiseNow')} onPress={() => navigate('decks')} />
        </View>
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  centered: {
    alignItems: 'center',
    gap: spacing.lg,
  },
  gap: {
    gap: spacing.lg,
  },
  header: {
    gap: spacing.md,
  },
  headerWide: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  titleBlock: {
    gap: spacing.xs,
    flexShrink: 1,
  },
  title: {
    fontSize: 28,
    fontWeight: '800',
    letterSpacing: -0.5,
  },
  heading: {
    fontSize: 22,
    fontWeight: '700',
  },
  sectionTitle: {
    fontSize: 20,
    fontWeight: '700',
  },
  shopHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  tool: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  toolEmoji: {
    fontSize: 16,
  },
  toolLabel: {
    fontSize: 14,
    fontWeight: '700',
  },
  categoryBlock: {
    gap: spacing.md,
  },
  categoryTitle: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.8,
    textTransform: 'uppercase',
  },
  shopGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  plantCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    flexGrow: 1,
    flexBasis: 210,
  },
  plantEmoji: {
    fontSize: 26,
  },
  plantText: {
    flexShrink: 1,
    flexGrow: 1,
  },
  plantName: {
    fontSize: 15,
    fontWeight: '700',
  },
  plantJa: {
    fontSize: 13,
  },
  price: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },
  priceText: {
    fontSize: 15,
    fontWeight: '700',
  },
  muted: {
    fontSize: 15,
    lineHeight: 22,
  },
  mutedCenter: {
    fontSize: 14,
    lineHeight: 20,
    textAlign: 'center',
  },
});
