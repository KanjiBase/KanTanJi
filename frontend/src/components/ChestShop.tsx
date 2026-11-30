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
  /** Which of the chests to show: all of them by default. */
  show?: (chest: ChestType) => boolean;
  /** Put a garden item just won into the scene. */
  onPlace?: (plant: Plant) => void;
  /** After every opening: a page showing what came out can reload. */
  onOpened?: (opened: OpenedChest) => void;
};

/** A chest being opened: one you were given, or one being bought. */
type Opening = { chest: ChestType; owned: boolean };

/**
 * Chests other than the streak's: the ones you were given and have not opened
 * (the chest every finished practice gives), and the ones for sale, bought
 * with bamboo and opened at once. Which chests there are, what they drop, what
 * they cost and which one practice gives all come from the server
 * (`data/chests.json`), so a new chest needs no change here.
 *
 * The list is kept on the device, so offline it still shows what is waiting;
 * opening and buying need a connection, because the server rolls the drops.
 */
export default function ChestShop({ show = () => true, onPlace, onOpened }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { bamboo, ownedChests, pending, openChest } = useGarden();
  const { isOnline } = useNetwork();
  const [chests, setChests] = useState<ChestType[] | null>(null);
  const [opening, setOpening] = useState<Opening | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    // Offline this answers with the copy the last sync kept.
    listChests(controller.signal)
      .then((list) => setChests(list.chests))
      .catch(() => undefined);
    return () => controller.abort();
  }, [isOnline]);

  const givenForPractice = (chest: ChestType) => chest.practice_min_ratio != null;
  const listed = (chests ?? []).filter(
    (chest) => !chest.earned && (chest.cost !== null || givenForPractice(chest)) && show(chest),
  );
  if (listed.length === 0) return null;
  const affordable = (chest: ChestType) => (chest.cost ? Math.floor(bamboo / chest.cost) : 99);
  const contents = (chest: ChestType) =>
    [
      chest.drops.items ? t('chests.items', { count: chest.drops.items }) : '',
      chest.drops.cards ? t('chests.cards', { count: chest.drops.cards }) : '',
    ]
      .filter(Boolean)
      .join(' · ');
  const waiting = opening ? (ownedChests[opening.chest.id] ?? 0) : 0;

  return (
    <View style={styles.list}>
      {listed.map((chest) => {
        const owned = ownedChests[chest.id] ?? 0;
        // Practice still in the queue: given once it syncs, not openable yet.
        const coming = givenForPractice(chest) ? pending.chests : 0;
        return (
          <View key={chest.id} style={[styles.chest, { borderColor: palette.border, backgroundColor: palette.surfaceAlt }]}>
            <ChestArt size={44} />
            <View style={styles.text}>
              <Text style={[styles.name, { color: palette.text }]}>{chestName(chest, language)}</Text>
              <Text style={[styles.muted, { color: palette.textMuted }]}>{contents(chest)}</Text>
              {givenForPractice(chest) ? (
                <Text style={[styles.muted, { color: palette.textMuted }]}>
                  {t('chests.forPractice', { percent: Math.round((chest.practice_min_ratio ?? 0) * 100) })}
                </Text>
              ) : null}
              {owned > 0 || coming > 0 ? (
                <Text style={[styles.waiting, { color: palette.success }]}>
                  {[
                    owned > 0 ? t('chests.owned', { count: owned }) : '',
                    coming > 0 ? t('chests.coming', { count: coming }) : '',
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </Text>
              ) : null}
            </View>
            <View style={styles.actions}>
              {owned > 0 ? (
                <Button
                  size="sm"
                  label={t('chests.open', { count: owned })}
                  disabled={!isOnline}
                  onPress={() => setOpening({ chest, owned: true })}
                />
              ) : null}
              {chest.cost !== null ? (
                <View style={styles.buy}>
                  <BambooBadge amount={chest.cost} />
                  <Button
                    size="sm"
                    variant={owned > 0 ? 'secondary' : 'primary'}
                    label={t('chests.buy')}
                    disabled={!isOnline || bamboo < chest.cost}
                    onPress={() => setOpening({ chest, owned: false })}
                  />
                </View>
              ) : null}
            </View>
          </View>
        );
      })}
      {!isOnline ? (
        <Text style={[styles.muted, { color: palette.warning }]}>{t('streak.chestNeedsConnection')}</Text>
      ) : null}

      <ChestDialog
        visible={opening !== null}
        title={opening ? chestName(opening.chest, language) : ''}
        subtitle={
          !opening
            ? undefined
            : opening.owned
              ? t('chests.openSubtitle', { count: waiting, contents: contents(opening.chest) })
              : t('chests.buySubtitle', { cost: opening.chest.cost ?? 0, contents: contents(opening.chest) })
        }
        // How many more can be opened: the ones waiting, or what the bamboo buys.
        remaining={!opening ? 0 : opening.owned ? waiting : affordable(opening.chest)}
        openLabel={opening?.owned ? t('streak.openChest') : t('chests.buyAndOpen', { cost: opening?.chest.cost ?? 0 })}
        againLabel={
          opening?.owned
            ? t('streak.openAnother', { count: waiting })
            : t('chests.buyAnother', { cost: opening?.chest.cost ?? 0 })
        }
        onOpen={async () => {
          if (!opening) return null;
          const opened = await openChest(opening.chest.id, opening.owned);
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
  waiting: { fontSize: 13, lineHeight: 19, fontWeight: '700' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  buy: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
});
