import React, { useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { chestName } from '../api/garden';
import PlantArt from '../components/art';
import BambooBadge, { BambooIcon } from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ChestDialog, { ChestArt } from '../components/ChestDialog';
import ChestShop from '../components/ChestShop';
import ConfirmDialog from '../components/ConfirmDialog';
import GardenCanvas from '../components/GardenCanvas';
import GardenFullscreen, {
  enterBrowserFullscreen,
  leaveBrowserFullscreen,
  type GardenTools,
} from '../components/GardenFullscreen';
import GardenIcon from '../components/GardenIcons';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import { useGarden } from '../context/GardenContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n, type TranslationKey } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import type { CareStage, Ground, Plant } from '../types';

/** i18n keys for the shop's category headings. */
const CATEGORY_KEYS: Record<string, TranslationKey> = {
  plants: 'garden.categoryPlants',
  water: 'garden.categoryWater',
  decor: 'garden.categoryDecor',
  animals: 'garden.categoryAnimals',
};

const GROUND_KEYS: Record<Ground, TranslationKey> = {
  dirt: 'garden.groundDirt',
  grass: 'garden.groundGrass',
  moss: 'garden.groundMoss',
  sand: 'garden.groundSand',
};

const CARE_KEYS: Record<CareStage, TranslationKey> = {
  thriving: 'garden.careThriving',
  recovering: 'garden.careRecovering',
  wilting: 'garden.careWilting',
  wilted: 'garden.careWilted',
};

const SCALE_STEP = 0.2;

export default function GardenScreen() {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { width, height, isWide } = useResponsive();
  // A phone either way up: its short side is what gives it away.
  const isPhone = Math.min(width, height) < 600;
  const { navigate } = useNavigation();
  const {
    garden,
    shop,
    isLoading,
    error,
    bamboo,
    plantById,
    place,
    move,
    resize,
    restack,
    remove,
    clearAll,
    chooseGround,
    dismissError,
    streak,
    chests,
    inventory,
    rules,
    openChest,
  } = useGarden();
  const { isOnline } = useNetwork();
  const { chestsEarned, dismissChests } = useSync();

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [placingId, setPlacingId] = useState<string | null>(null);
  //-- Whether the armed placement takes an item off the shelf rather than buying one.
  const [fromShelf, setFromShelf] = useState(false);
  const [chestOpen, setChestOpen] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [confirmingClear, setConfirmingClear] = useState(false);
  const [measured, setMeasured] = useState<number | null>(null);
  const [fullscreen, setFullscreen] = useState(false);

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

  const selected = garden.items.find((item) => item.id === selectedId) ?? null;
  const selectedPlant = selected ? plantById(selected.plant_id) : undefined;
  const placing = placingId ? (plantById(placingId) ?? null) : null;

  // Measured rather than derived from the window: the sidebar takes a chunk of
  // the content column on a desktop-sized screen.
  const fallbackWidth = Math.min(width - spacing.lg * 2, 880) - spacing.xl * 2;
  const sceneWidth = Math.max(260, Math.min(measured ?? fallbackWidth, 820));
  const sceneHeight = Math.round(Math.max(240, Math.min(sceneWidth * 0.64, 460)));

  const placeAt = async (x: number, y: number) => {
    if (!placing) return;
    setNote(null);
    await place(placing.id, x, y, { fromInventory: fromShelf });
    // One tap, one item: staying armed makes it far too easy to spend a whole
    // balance by tapping around.
    setPlacingId(null);
    setFromShelf(false);
  };

  const arm = (plantId: string, shelf: boolean) => {
    const already = placingId === plantId && fromShelf === shelf;
    setNote(null);
    setSelectedId(null);
    setPlacingId(already ? null : plantId);
    setFromShelf(!already && shelf);
  };

  const shelf = Object.entries(inventory)
    .map(([plantId, count]) => ({ plant: plantById(plantId), count }))
    .filter((entry): entry is { plant: Plant; count: number } => Boolean(entry.plant) && entry.count > 0);

  const selectItem = (id: number | null) => {
    setSelectedId(id);
    dismissError();
  };

  /** What the editing buttons do to the selected item, on the page and full screen alike. */
  const tools: GardenTools = {
    smaller: () => {
      if (selected) void resize(selected.id, Math.max(0.4, selected.scale - SCALE_STEP));
    },
    bigger: () => {
      if (selected) void resize(selected.id, Math.min(2.5, selected.scale + SCALE_STEP));
    },
    front: () => {
      if (selected) void restack(selected.id, 'front');
    },
    back: () => {
      if (selected) void restack(selected.id, 'back');
    },
    remove: () => {
      if (!selected) return;
      void remove(selected.id).then(() => setSelectedId(null));
    },
  };

  const openFullscreen = () => {
    // Asked for in the tap itself: browsers grant the whole screen only then.
    enterBrowserFullscreen();
    setFullscreen(true);
  };
  const closeFullscreen = () => {
    leaveBrowserFullscreen();
    setFullscreen(false);
  };

  const care = garden.care;
  const careTone = care.stage === 'thriving' ? 'success' : care.stage === 'recovering' ? 'info' : 'error';

  return (
    <Screen>
      <View style={[styles.header, isWide && styles.headerWide]}>
        <View style={styles.titleBlock}>
          <Text style={[styles.title, { color: palette.text }]}>{t('garden.title')}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('garden.subtitle')}</Text>
        </View>
        <BambooBadge amount={bamboo} size="large" />
      </View>

      {/* The whole point of the garden: it notices whether you have been back. */}
      <Banner tone={careTone}>
        {care.stage === 'thriving'
          ? t('garden.careThriving')
          : care.stage === 'recovering'
            ? t('garden.careRecovering', { count: care.sessions_to_recover })
            : t(CARE_KEYS[care.stage], {
                days: Math.max(1, Math.round(care.idle_hours / 24)),
                count: care.sessions_to_recover || 3,
              })}
      </Banner>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {note ? <Banner>{note}</Banner> : null}

      {/* The streak towards the next chest. Practice still waiting to sync
          already counts here; the chest itself is earned on the server. */}
      <Card>
        <View style={styles.gap}>
          <View style={styles.streakHead}>
            <View style={styles.titleBlock}>
              <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('streak.title')}</Text>
              <Text style={[styles.hintLeft, { color: palette.textMuted }]}>
                {t('streak.howTo', {
                  days: rules.streak_days,
                  half: rules.streak_half_sessions,
                  percent: Math.round(rules.streak_half_ratio * 100),
                })}
              </Text>
            </View>
            <Button
              size="sm"
              label={chests > 0 ? t('streak.openChestCount', { count: chests }) : t('streak.noChest')}
              disabled={chests <= 0 || !isOnline}
              onPress={() => {
                dismissChests();
                setChestOpen(true);
              }}
            />
          </View>

          <View style={styles.week} accessibilityLabel={t('streak.weekLabel', { filled: streak.filled, days: rules.streak_days })}>
            {Array.from({ length: rules.streak_days }, (_, index) => {
              const done = index < streak.filled;
              const isToday = !streak.todayComplete && index === streak.filled;
              const last = index === rules.streak_days - 1;
              return (
                <View
                  key={index}
                  style={[
                    styles.slot,
                    {
                      backgroundColor: done ? palette.successSoft : palette.surfaceAlt,
                      borderColor: done ? palette.success : isToday ? palette.primary : palette.border,
                      borderStyle: isToday ? 'dashed' : 'solid',
                    },
                  ]}
                >
                  {last ? (
                    <ChestArt size={26} />
                  ) : (
                    <Text style={[styles.slotText, { color: done ? palette.success : palette.textMuted }]}>
                      {done ? '✓' : index + 1}
                    </Text>
                  )}
                </View>
              );
            })}
          </View>

          <Text style={[styles.hintLeft, { color: streak.todayComplete ? palette.success : palette.text }]}>
            {streak.todayComplete
              ? t('streak.todayDone')
              : t('streak.todayProgress', {
                  count: streak.todayQualifying,
                  half: rules.streak_half_sessions,
                })}
            {' · '}
            {t('streak.run', { count: streak.run })}
          </Text>
          {chests > 0 && !isOnline ? (
            <Text style={[styles.hintLeft, { color: palette.warning }]}>{t('streak.chestNeedsConnection')}</Text>
          ) : null}
        </View>
      </Card>

      <Card>
        <View
          style={styles.gap}
          onLayout={(event) => setMeasured(event.nativeEvent.layout.width)}
        >
          <View style={styles.sceneFrame}>
            <GardenCanvas
              items={garden.items}
              ground={garden.ground}
              health={care.health}
              plantById={plantById}
              width={sceneWidth}
              height={sceneHeight}
              selectedId={selectedId}
              onSelect={selectItem}
              onMove={move}
              placing={placing}
              onPlaceAt={placeAt}
              emptyHint={t('garden.emptyScene')}
            />
            {/* A phone shows the garden no bigger than a postcard: offer the
                whole screen. */}
            {isPhone ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={t('garden.fullscreen')}
                onPress={openFullscreen}
                hitSlop={6}
                style={({ hovered }: any) => [
                  styles.expand,
                  { backgroundColor: hovered ? palette.surfaceAlt : palette.surface, borderColor: palette.border },
                ]}
              >
                <GardenIcon name="expand" size={20} color={palette.text} />
              </Pressable>
            ) : null}
          </View>

          <Text style={[styles.hint, { color: palette.textMuted }]}>
            {placing
              ? t('garden.tapToPlace', { name: placing.name })
              : selected
                ? t('garden.selectedHint', { name: selectedPlant?.name ?? '' })
                : t('garden.sceneHint')}
          </Text>

          {/* The editing toolbar. Shown only with something selected, so the
              page is not a wall of disabled buttons the rest of the time. */}
          {selected ? (
            <View style={styles.toolbar}>
              <ToolButton label={t('garden.smaller')} onPress={tools.smaller} />
              <Text style={[styles.scaleReadout, { color: palette.textMuted }]}>
                {Math.round(selected.scale * 100)}%
              </Text>
              <ToolButton label={t('garden.bigger')} onPress={tools.bigger} />
              <ToolButton label={t('garden.toFront')} onPress={tools.front} />
              <ToolButton label={t('garden.toBack')} onPress={tools.back} />
              <ToolButton label={t('garden.removeItem')} tone="danger" onPress={tools.remove} />
            </View>
          ) : null}
        </View>
      </Card>

      {/* Chests other than the streak's: the one practice gives, waiting to be
          opened, and the ones bought with bamboo. Under the garden, so what
          comes out of one is placed in view. */}
      <Card>
        <View style={styles.gap}>
          <View style={styles.titleBlock}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('chests.title')}</Text>
            <Text style={[styles.hintLeft, { color: palette.textMuted }]}>
              {rules.practice_chest
                ? t('chests.subtitlePractice', { name: chestName(rules.practice_chest, language) })
                : t('chests.subtitle')}
            </Text>
          </View>
          <ChestShop onPlace={(plant) => arm(plant.id, true)} />
        </View>
      </Card>

      <Card>
        <View style={styles.gap}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('garden.ground')}</Text>
          <OptionRow<Ground>
            selected={garden.ground}
            onSelect={chooseGround}
            choices={garden.grounds.map((value) => ({ value, label: t(GROUND_KEYS[value]) }))}
          />
          <View style={styles.sceneActions}>
            <Button
              label={t('garden.clearScene')}
              variant="ghost"
              onPress={() => setConfirmingClear(true)}
              disabled={garden.items.length === 0}
            />
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t('garden.itemCount', { count: garden.items.length })}
            </Text>
          </View>
        </View>
      </Card>

      {shelf.length > 0 ? (
        <View style={styles.categoryBlock}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('streak.shelf')}</Text>
          <Text style={[styles.hintLeft, { color: palette.textMuted }]}>{t('streak.shelfHint')}</Text>
          <View style={styles.shopGrid}>
            {shelf.map(({ plant, count }) => {
              const armed = placingId === plant.id && fromShelf;
              return (
                <Pressable
                  key={plant.id}
                  accessibilityRole="button"
                  accessibilityState={{ selected: armed }}
                  accessibilityLabel={t('streak.shelfItem', { name: plant.name, count })}
                  onPress={() => arm(plant.id, true)}
                  style={({ hovered }: any) => [
                    styles.plantCard,
                    {
                      backgroundColor: armed ? palette.primarySoft : palette.surface,
                      borderColor: armed ? palette.primary : hovered ? palette.textMuted : palette.border,
                    },
                  ]}
                >
                  <View
                    style={[styles.plantWell, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}
                  >
                    <PlantArt plantId={plant.id} size={42} fallbackEmoji={plant.emoji} />
                  </View>
                  <View style={styles.plantText}>
                    <Text style={[styles.plantName, { color: palette.text }]} numberOfLines={1}>
                      {plant.name}
                    </Text>
                    <Text style={[styles.plantJa, { color: palette.textMuted }]} numberOfLines={1}>
                      {plant.name_ja}
                    </Text>
                  </View>
                  <View style={styles.price}>
                    <Text style={[styles.priceText, { color: palette.success }]}>{t('streak.free')}</Text>
                    <Text style={[styles.count, { color: palette.textMuted }]}>×{count}</Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
      ) : null}

      <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('garden.shop')}</Text>

      {grouped.map(([category, plants]) => (
        <View key={category} style={styles.categoryBlock}>
          <Text style={[styles.categoryTitle, { color: palette.textMuted }]}>
            {category in CATEGORY_KEYS ? t(CATEGORY_KEYS[category]) : category}
          </Text>
          <View style={styles.shopGrid}>
            {plants.map((item) => {
              const armed = placingId === item.id && !fromShelf;
              const affordable = bamboo >= item.cost;
              return (
                <Pressable
                  key={item.id}
                  accessibilityRole="button"
                  accessibilityState={{ selected: armed, disabled: !affordable }}
                  disabled={!affordable}
                  onPress={() => arm(item.id, false)}
                  style={({ hovered }: any) => [
                    styles.plantCard,
                    {
                      backgroundColor: armed ? palette.primarySoft : palette.surface,
                      borderColor: armed
                        ? palette.primary
                        : hovered
                          ? palette.textMuted
                          : palette.border,
                      opacity: affordable ? 1 : 0.5,
                    },
                  ]}
                >
                  <View
                    style={[
                      styles.plantWell,
                      { backgroundColor: palette.surfaceAlt, borderColor: palette.border },
                    ]}
                  >
                    <PlantArt plantId={item.id} size={42} fallbackEmoji={item.emoji} />
                  </View>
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
                      style={[styles.priceText, { color: affordable ? palette.text : palette.danger }]}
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
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('garden.needMoreBody')}</Text>
          {/* The deck list, not a session: practice always starts from a deck
              the learner picked rather than from whichever one came first. */}
          <Button label={t('garden.practiseNow')} onPress={() => navigate('decks')} />
        </View>
      </Card>

      <ChestDialog
        visible={chestOpen}
        title={t('streak.chestTitle')}
        subtitle={t('streak.chestSubtitle', { count: chests })}
        remaining={chests}
        openLabel={t('streak.openChest')}
        againLabel={t('streak.openAnother', { count: chests })}
        onOpen={() => openChest()}
        onClose={() => setChestOpen(false)}
        onPlace={(plant) => {
          setChestOpen(false);
          arm(plant.id, true);
        }}
      />

      <GardenFullscreen
        visible={fullscreen}
        onClose={closeFullscreen}
        items={garden.items}
        ground={garden.ground}
        health={care.health}
        plantById={plantById}
        selected={selected}
        onSelect={selectItem}
        onMove={move}
        placing={placing}
        onPlaceAt={placeAt}
        onCancelPlacing={() => {
          setPlacingId(null);
          setFromShelf(false);
        }}
        shelf={shelf}
        shop={shop}
        bamboo={bamboo}
        onArm={arm}
        tools={tools}
        message={error ?? note}
        emptyHint={t('garden.emptySceneFullscreen')}
      />

      <ConfirmDialog
        visible={confirmingClear}
        title={t('garden.clearScene')}
        message={t('garden.clearConfirm')}
        confirmLabel={t('garden.clearScene')}
        destructive
        onCancel={() => setConfirmingClear(false)}
        onConfirm={async () => {
          setConfirmingClear(false);
          setSelectedId(null);
          await clearAll();
        }}
      />
    </Screen>
  );
}

function ToolButton({
  label,
  onPress,
  tone = 'normal',
}: {
  label: string;
  onPress: () => void;
  tone?: 'normal' | 'danger';
}) {
  const { palette } = useTheme();
  const colour = tone === 'danger' ? palette.danger : palette.text;
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      style={({ hovered }: any) => [
        styles.tool,
        {
          backgroundColor: hovered ? palette.surfaceAlt : palette.surface,
          borderColor: tone === 'danger' ? palette.danger : palette.border,
        },
      ]}
    >
      <Text style={[styles.toolLabel, { color: colour }]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  centered: { alignItems: 'center', gap: spacing.lg },
  gap: { gap: spacing.lg },
  header: { gap: spacing.md },
  headerWide: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  titleBlock: { gap: spacing.xs, flexShrink: 1 },
  title: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  heading: { fontSize: 22, fontWeight: '700' },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  toolbar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
  },
  tool: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  toolLabel: { fontSize: 14, fontWeight: '700' },
  sceneFrame: { alignSelf: 'center' },
  expand: {
    position: 'absolute',
    top: spacing.sm,
    right: spacing.sm,
    // Over the items: the scene keeps their stacking to itself.
    zIndex: 1,
    width: 36,
    height: 36,
    borderRadius: radius.sm,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    opacity: 0.92,
  },
  scaleReadout: { fontSize: 14, fontWeight: '700', minWidth: 48, textAlign: 'center' },
  sceneActions: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  categoryBlock: { gap: spacing.md },
  categoryTitle: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.8,
    textTransform: 'uppercase',
  },
  shopGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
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
  plantWell: {
    width: 48,
    height: 48,
    borderRadius: radius.md,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  plantText: { flexShrink: 1, flexGrow: 1 },
  plantName: { fontSize: 15, fontWeight: '700' },
  plantJa: { fontSize: 13 },
  price: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  priceText: { fontSize: 15, fontWeight: '700' },
  muted: { fontSize: 15, lineHeight: 22 },
  hint: { fontSize: 14, lineHeight: 20, textAlign: 'center' },
  hintLeft: { fontSize: 14, lineHeight: 20 },
  streakHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  week: { flexDirection: 'row', gap: spacing.sm, flexWrap: 'wrap' },
  slot: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  slotText: { fontSize: 15, fontWeight: '800' },
  count: { fontSize: 13, fontWeight: '700' },
});
