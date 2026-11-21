import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { chestName, listChests, type ChestType, type OpenedChest } from '../api/garden';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { Plant } from '../types';
import BambooBadge from './Bamboo';
import Button from './Button';
import ChestDialog, { ChestArt } from './ChestDialog';

type Props = {
  /** Which of the chests for sale to show: all of them by default. */
  show?: (chest: ChestType) => boolean;
  /** Put a garden item just won into the scene. */
  onPlace?: (plant: Plant) => void;
  /** After every opening: a page showing what came out can reload. */
  onOpened?: (opened: OpenedChest) => void;
};

/**
 * Chests for sale, each bought with bamboo and opened at once. Which chests
 * there are, what they drop and what they cost all come from the server
 * (`data/chests.json`), so a new chest needs no change here.
 */
export default function ChestShop({ show = () => true, onPlace, onOpened }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { bamboo, openChest } = useGarden();
  const { isOnline } = useNetwork();
  const [chests, setChests] = useState<ChestType[] | null>(null);
  const [opening, setOpening] = useState<ChestType | null>(null);

  useEffect(() => {
    if (!isOnline) return;
    const controller = new AbortController();
    listChests(controller.signal)
      .then((list) => setChests(list.chests))
      .catch(() => undefined);
    return () => controller.abort();
  }, [isOnline]);

  const forSale = (chests ?? []).filter((chest) => !chest.earned && chest.cost !== null && show(chest));
  if (forSale.length === 0) return null;
  const affordable = (chest: ChestType) => (chest.cost ? Math.floor(bamboo / chest.cost) : 99);
  const contents = (chest: ChestType) =>
    [
      chest.drops.items ? t('chests.items', { count: chest.drops.items }) : '',
      chest.drops.cards ? t('chests.cards', { count: chest.drops.cards }) : '',
    ]
      .filter(Boolean)
      .join(' · ');

  return (
    <View style={styles.list}>
      {forSale.map((chest) => {
        const cost = chest.cost ?? 0;
        return (
          <View key={chest.id} style={[styles.chest, { borderColor: palette.border, backgroundColor: palette.surfaceAlt }]}>
            <ChestArt size={44} />
            <View style={styles.text}>
              <Text style={[styles.name, { color: palette.text }]}>{chestName(chest, language)}</Text>
              <Text style={[styles.muted, { color: palette.textMuted }]}>{contents(chest)}</Text>
            </View>
            <BambooBadge amount={cost} />
            <Button
              size="sm"
              label={t('chests.buy')}
              disabled={!isOnline || bamboo < cost}
              onPress={() => setOpening(chest)}
            />
          </View>
        );
      })}
      {!isOnline ? (
        <Text style={[styles.muted, { color: palette.warning }]}>{t('streak.chestNeedsConnection')}</Text>
      ) : null}

      <ChestDialog
        visible={opening !== null}
        title={opening ? chestName(opening, language) : ''}
        subtitle={opening ? t('chests.buySubtitle', { cost: opening.cost ?? 0, contents: contents(opening) }) : undefined}
        remaining={opening ? affordable(opening) : 0}
        openLabel={t('chests.buyAndOpen', { cost: opening?.cost ?? 0 })}
        againLabel={t('chests.buyAnother', { cost: opening?.cost ?? 0 })}
        onOpen={async () => {
          if (!opening) return null;
          const opened = await openChest(opening.id);
          if (opened) onOpened?.(opened);
          return opened;
        }}
        onPlace={
          onPlace
            ? (plant) => {
                setOpening(null);
                onPlace(plant);
              }
            : undefined
        }
        onClose={() => setOpening(null)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.sm },
  chest: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  text: { flex: 1, minWidth: 140, gap: 2 },
  name: { fontSize: 16, fontWeight: '700' },
  muted: { fontSize: 13, lineHeight: 19 },
});
