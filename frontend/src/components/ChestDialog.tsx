import React, { useEffect, useRef, useState } from 'react';
import { Animated, Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Defs, Path, RadialGradient, Rect, Stop } from 'react-native-svg';

import type { OpenedChest } from '../api/garden';
import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { Plant, Rarity } from '../types';
import PlantArt from './art';
import Button from './Button';
import Dialog from './Dialog';
import KanjiCard from './KanjiCard';
import { RARITY_COLORS, RARITY_KEYS } from './rarity';

type Props = {
  visible: boolean;
  /** While closed: what chest this is, and a line about it. */
  title: string;
  subtitle?: string;
  /** How many more can be opened now: chests waiting, or how many the bamboo buys. */
  remaining: number;
  /** The button that opens one (for a bought chest: buys it and opens it). */
  openLabel: string;
  /** Once one is open: the button that opens the next. */
  againLabel: string;
  /** Opens one on the server; null when it could not be opened. */
  onOpen: () => Promise<OpenedChest | null>;
  /** Put a garden item just won into the scene (arms a free placement). */
  onPlace?: (plant: Plant) => void;
  onClose: () => void;
};

/** One thing out of the chest, as the reveal shows it. */
type Drop =
  | { kind: 'item'; key: string; rarity: Rarity; plant: Plant }
  | { kind: 'card'; key: string; rarity: Rarity; face: string; meaning: string; isNew: boolean };

const STAGE = 168;

/**
 * Opening a chest: the chest shakes while the server rolls, then what came out
 * appears, each with a glow in its rarity's colour — a garden item, a
 * collectible card, or both.
 *
 * The glow lives here and only here. On the shelf and in the scene an item is
 * drawn exactly like a bought one, so a garden never turns into a loot table.
 */
export default function ChestDialog({
  visible,
  title,
  subtitle,
  remaining,
  openLabel,
  againLabel,
  onOpen,
  onPlace,
  onClose,
}: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();

  const [opened, setOpened] = useState<OpenedChest | null>(null);
  const [busy, setBusy] = useState(false);
  const shake = useRef(new Animated.Value(0)).current;
  const reveal = useRef(new Animated.Value(0)).current;

  // Every visit starts at a closed chest.
  useEffect(() => {
    if (visible) {
      setOpened(null);
      reveal.setValue(0);
    }
  }, [visible, reveal]);

  const open = async () => {
    if (busy) return;
    setBusy(true);
    reveal.setValue(0);
    const wobble = Animated.loop(
      Animated.sequence([
        Animated.timing(shake, { toValue: 1, duration: 70, useNativeDriver: true }),
        Animated.timing(shake, { toValue: -1, duration: 140, useNativeDriver: true }),
        Animated.timing(shake, { toValue: 0, duration: 70, useNativeDriver: true }),
      ]),
    );
    wobble.start();
    // A moment of anticipation even when the server answers at once.
    const [result] = await Promise.all([onOpen(), new Promise((resolve) => setTimeout(resolve, 600))]);
    wobble.stop();
    shake.setValue(0);
    setBusy(false);
    if (!result) return;
    setOpened(result);
    Animated.spring(reveal, {
      toValue: 1,
      friction: 5,
      tension: 60,
      useNativeDriver: true,
    }).start();
  };

  // A server from before chests dropped several things sends only `plant`.
  const items = opened ? (opened.items?.length ? opened.items : opened.plant ? [opened.plant] : []) : [];
  const drops: Drop[] = opened
    ? [
        ...items.map((plant, index): Drop => ({ kind: 'item', key: `i${index}`, rarity: plant.rarity ?? 'common', plant })),
        ...(opened.cards ?? []).map(
          (drop, index): Drop => ({
            kind: 'card',
            key: `c${index}`,
            rarity: drop.rarity,
            face: drop.card.face,
            meaning: drop.card.meanings[language] ?? Object.values(drop.card.meanings)[0] ?? '',
            isNew: drop.new,
          }),
        ),
      ]
    : [];
  const firstItem = items[0] ?? null;

  return (
    <Dialog
      visible={visible}
      title={opened ? t('streak.chestOpenedTitle') : title}
      subtitle={opened ? undefined : subtitle}
      onClose={onClose}
      footer={
        opened ? (
          <>
            <Button label={t('streak.later')} variant="secondary" onPress={onClose} />
            {remaining > 0 ? (
              <Button
                label={againLabel}
                variant="secondary"
                onPress={() => {
                  setOpened(null);
                  void open();
                }}
              />
            ) : null}
            {firstItem && onPlace ? (
              <Button label={t('streak.placeNow')} onPress={() => onPlace(firstItem)} />
            ) : null}
          </>
        ) : (
          <>
            <Button label={t('common.close')} variant="secondary" onPress={onClose} />
            <Button label={openLabel} onPress={open} loading={busy} disabled={remaining <= 0} />
          </>
        )
      }
    >
      {opened ? (
        <Animated.View
          style={[
            styles.drops,
            {
              opacity: reveal,
              transform: [{ scale: reveal.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] }) }],
            },
          ]}
        >
          {drops.map((drop) => (
            <DropView key={drop.key} drop={drop} />
          ))}
        </Animated.View>
      ) : (
        <View style={styles.stage}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={openLabel}
            disabled={busy || remaining <= 0}
            onPress={open}
          >
            <Animated.View
              style={{
                transform: [
                  { rotate: shake.interpolate({ inputRange: [-1, 1], outputRange: ['-6deg', '6deg'] }) },
                ],
              }}
            >
              <ChestArt size={140} />
            </Animated.View>
          </Pressable>
        </View>
      )}
    </Dialog>
  );
}

/** One drop: its glow, the item or the card, and what it is. */
function DropView({ drop }: { drop: Drop }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const glow = RARITY_COLORS[drop.rarity];
  const name = drop.kind === 'item' ? drop.plant.name : drop.face;
  const gradient = `rarityGlow-${drop.key}`;
  return (
    <View style={styles.drop}>
      <View style={styles.reveal}>
        {/* The glow: a soft radial halo, plus a shadow in the same colour. */}
        <View style={StyleSheet.absoluteFill} pointerEvents="none">
          <Svg width={STAGE} height={STAGE}>
            <Defs>
              <RadialGradient id={gradient} cx="50%" cy="50%" r="50%">
                <Stop offset="0" stopColor={glow} stopOpacity={0.85} />
                <Stop offset="0.45" stopColor={glow} stopOpacity={0.4} />
                <Stop offset="1" stopColor={glow} stopOpacity={0} />
              </RadialGradient>
            </Defs>
            <Circle cx={STAGE / 2} cy={STAGE / 2} r={STAGE / 2} fill={`url(#${gradient})`} />
          </Svg>
        </View>
        <View
          testID={drop.kind === 'item' ? 'chest-drop' : 'chest-card'}
          accessibilityLabel={t('streak.dropLabel', { name, rarity: t(RARITY_KEYS[drop.rarity]) })}
        >
          {drop.kind === 'item' ? (
            // One inline boxShadow: split across style objects, react-native-web
            // resolves the shadow per object and loses the blur.
            <View style={[styles.well, { borderColor: glow, boxShadow: `0 0 32px 8px ${glow}` }]}>
              <PlantArt plantId={drop.plant.id} size={80} fallbackEmoji={drop.plant.emoji} />
            </View>
          ) : (
            <KanjiCard face={drop.face} rarity={drop.rarity} width={88} />
          )}
        </View>
      </View>
      <View style={styles.caption}>
        <View style={[styles.rarityPill, { backgroundColor: glow }]}>
          <Text style={styles.rarityText}>{t(RARITY_KEYS[drop.rarity])}</Text>
        </View>
        {drop.kind === 'item' ? (
          <>
            <Text style={[styles.name, { color: palette.text }]}>{drop.plant.name}</Text>
            <Text style={[styles.nameJa, { color: palette.textMuted }]}>{drop.plant.name_ja}</Text>
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('streak.onTheShelf')}</Text>
          </>
        ) : (
          <>
            <Text style={[styles.name, { color: palette.text }]}>
              {drop.isNew ? `${t('cards.newCard')} · ` : ''}
              {drop.face}
            </Text>
            <Text style={[styles.nameJa, { color: palette.textMuted }]} numberOfLines={2}>
              {drop.meaning}
            </Text>
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('cards.inCollection')}</Text>
          </>
        )}
      </View>
    </View>
  );
}

/** A wooden chest with gold bands, in the art's `0 0 100 100` box. */
export function ChestArt({ size }: { size: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 100 100">
      {/* lid */}
      <Path d="M14 46 Q14 22 50 22 Q86 22 86 46 Z" fill="#9A5B2E" />
      <Path d="M14 46 Q14 22 50 22 Q86 22 86 46" fill="none" stroke="#6E3D1C" strokeWidth={2} />
      {/* body */}
      <Rect x={14} y={46} width={72} height={38} rx={3} fill="#B06A35" />
      <Rect x={14} y={46} width={72} height={38} rx={3} fill="none" stroke="#6E3D1C" strokeWidth={2} />
      {/* gold bands */}
      <Rect x={24} y={24} width={7} height={60} fill="#E9B530" />
      <Rect x={69} y={24} width={7} height={60} fill="#E9B530" />
      <Rect x={14} y={44} width={72} height={5} fill="#E9B530" />
      {/* lock */}
      <Rect x={43} y={42} width={14} height={16} rx={2} fill="#F5C842" stroke="#8A6512" strokeWidth={1.5} />
      <Circle cx={50} cy={49} r={2.2} fill="#5A3E0A" />
      <Rect x={49.2} y={50} width={1.6} height={4} fill="#5A3E0A" />
    </Svg>
  );
}

const styles = StyleSheet.create({
  stage: {
    height: 200,
    alignItems: 'center',
    justifyContent: 'center',
  },
  drops: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    gap: spacing.lg,
  },
  drop: { alignItems: 'center', width: STAGE, gap: spacing.xs },
  reveal: {
    width: STAGE,
    height: STAGE,
    alignItems: 'center',
    justifyContent: 'center',
  },
  well: {
    width: 108,
    height: 108,
    borderRadius: 54,
    borderWidth: 3,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(255, 255, 255, 0.12)',
  },
  caption: { alignItems: 'center', gap: spacing.xs },
  rarityPill: {
    borderRadius: radius.pill,
    paddingVertical: 3,
    paddingHorizontal: spacing.md,
  },
  rarityText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1,
    textTransform: 'uppercase',
  },
  name: { fontSize: 18, fontWeight: '800', textAlign: 'center' },
  nameJa: { fontSize: 14, textAlign: 'center' },
  hint: { fontSize: 12, textAlign: 'center' },
});
