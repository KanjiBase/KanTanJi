import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  Modal,
  PanResponder,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
  type ModalProps,
  type PanResponderGestureState,
  type ScrollViewInstance,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { GardenItem, Ground, Plant } from '../types';
import PlantArt from './art';
import BambooBadge, { BambooIcon } from './Bamboo';
import GardenCanvas, { sceneDelta } from './GardenCanvas';
import GardenIcon, { type GardenIconName } from './GardenIcons';

/** The shapes the scene may take, wide over high: no squarer, no flatter. */
const MIN_RATIO = 1.25;
const MAX_RATIO = 2.2;
const ORIENTATIONS: ModalProps['supportedOrientations'] = ['portrait', 'landscape', 'landscape-left', 'landscape-right'];

export type GardenTools = {
  smaller: () => void;
  bigger: () => void;
  front: () => void;
  back: () => void;
  remove: () => void;
};

type Props = {
  visible: boolean;
  onClose: () => void;
  items: GardenItem[];
  ground: Ground;
  health: number;
  plantById: (plantId: string) => Plant | undefined;
  selected: GardenItem | null;
  onSelect: (itemId: number | null) => void;
  onMove: (itemId: number, x: number, y: number) => void | Promise<void>;
  placing: Plant | null;
  onPlaceAt: (x: number, y: number) => void;
  onCancelPlacing: () => void;
  /** Items won from chests: placed for free. */
  shelf: { plant: Plant; count: number }[];
  shop: Plant[];
  bamboo: number;
  onArm: (plantId: string, fromShelf: boolean) => void;
  tools: GardenTools;
  /** An error or a note to show over the scene. */
  message: string | null;
  emptyHint: string;
};

/**
 * Asks the browser for the whole screen, which on a phone hides the address
 * bar and gives the garden that much more room. Must be called from the tap
 * that opens the full-screen garden: browsers only allow it then. Where it is
 * not offered (an iPhone), nothing happens and the overlay fills the page.
 */
export function enterBrowserFullscreen() {
  if (Platform.OS !== 'web' || typeof document === 'undefined') return;
  try {
    const request = document.documentElement.requestFullscreen?.();
    request?.catch(() => undefined);
  } catch {
    // Not offered here: the overlay alone will do.
  }
}

export function leaveBrowserFullscreen() {
  if (Platform.OS !== 'web' || typeof document === 'undefined' || !document.fullscreenElement) return;
  document.exitFullscreen?.().catch(() => undefined);
}

/** The largest scene of an allowed shape that fits the space. */
function fitScene(width: number, height: number) {
  let w = width;
  let h = height;
  if (w / h > MAX_RATIO) w = h * MAX_RATIO;
  if (w / h < MIN_RATIO) h = w / MIN_RATIO;
  return { width: Math.max(0, Math.floor(w)), height: Math.max(0, Math.floor(h)) };
}

/**
 * The garden on the whole screen, for a phone, where the page shows it no
 * bigger than a postcard.
 *
 * Landscape suits a garden, so it opens turned: on a phone held upright the
 * whole view is drawn a quarter turn clockwise, to be read with the phone on
 * its side. That works whether or not the phone's own rotation is locked. If
 * the phone does rotate the page, the window turns wide and the view simply
 * stops turning itself. The turn button switches back to upright.
 *
 * Everything the page offers for editing is here too, so nothing needs the
 * overlay closed: the buttons down the side (along the bottom when upright)
 * resize, restack and remove the selected item, and *Add* opens a strip of
 * the shelf and the shop to place from.
 */
export default function GardenFullscreen({
  visible,
  onClose,
  items,
  ground,
  health,
  plantById,
  selected,
  onSelect,
  onMove,
  placing,
  onPlaceAt,
  onCancelPlacing,
  shelf,
  shop,
  bamboo,
  onArm,
  tools,
  message,
  emptyHint,
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const window = useWindowDimensions();
  const insets = useSafeAreaInsets();
  // What is left of the window beside the phone's bars and cutout.
  const screen = {
    width: window.width - insets.left - insets.right,
    height: window.height - insets.top - insets.bottom,
  };
  const [turn, setTurn] = useState(true);
  const [trayOpen, setTrayOpen] = useState(false);
  const [stage, setStage] = useState<{ width: number; height: number } | null>(null);

  useEffect(() => {
    if (!visible) setTrayOpen(false);
  }, [visible]);

  const upright = screen.height > screen.width;
  const turned = upright && turn;
  // The frame is laid out as if the screen were the other way round, then
  // turned to fit it.
  const frameWidth = turned ? screen.height : screen.width;
  const frameHeight = turned ? screen.width : screen.height;
  const wide = frameWidth >= frameHeight;
  const scene = stage ? fitScene(stage.width - spacing.sm * 2, stage.height - spacing.sm * 2) : null;

  const pick = (plantId: string, fromShelf: boolean) => {
    onArm(plantId, fromShelf);
    setTrayOpen(false);
  };

  const hint = message
    ? message
    : placing
      ? t('garden.tapToPlace', { name: placing.name })
      : selected
        ? t('garden.fullscreenSelected', { name: plantById(selected.plant_id)?.name ?? '' })
        : null;

  return (
    <Modal
      visible={visible}
      animationType="fade"
      onRequestClose={onClose}
      supportedOrientations={ORIENTATIONS}
      statusBarTranslucent
    >
      <View style={[styles.root, { backgroundColor: palette.background }]}>
        <View
          style={
            turned
              ? {
                  position: 'absolute',
                  width: frameWidth,
                  height: frameHeight,
                  left: insets.left + (screen.width - frameWidth) / 2,
                  top: insets.top + (screen.height - frameHeight) / 2,
                  transform: [{ rotate: '90deg' }],
                }
              : { position: 'absolute', ...insets }
          }
          testID="garden-fullscreen"
        >
          <View style={[styles.layout, { flexDirection: wide ? 'row' : 'column' }]}>
            <View
              style={styles.stage}
              onLayout={(event) => {
                const { width, height } = event.nativeEvent.layout;
                setStage((current) =>
                  current && current.width === width && current.height === height ? current : { width, height },
                );
              }}
            >
              {scene && scene.width > 0 && scene.height > 0 ? (
                <View style={{ width: scene.width, height: scene.height }}>
                  <GardenCanvas
                    items={items}
                    ground={ground}
                    health={health}
                    plantById={plantById}
                    width={scene.width}
                    height={scene.height}
                    selectedId={selected?.id ?? null}
                    onSelect={onSelect}
                    onMove={onMove}
                    placing={placing}
                    onPlaceAt={onPlaceAt}
                    emptyHint={emptyHint}
                    rotated={turned}
                  />

                  <View style={styles.overlayTop} pointerEvents="box-none">
                    <View style={[styles.pill, { backgroundColor: palette.surface, borderColor: palette.border }]} pointerEvents="none">
                      <BambooBadge amount={bamboo} />
                    </View>
                    {hint ? (
                      <View
                        style={[styles.pill, styles.hintPill, { backgroundColor: palette.surface, borderColor: message ? palette.danger : palette.border }]}
                        pointerEvents="box-none"
                      >
                        <Text style={[styles.hintText, { color: message ? palette.danger : palette.text }]} numberOfLines={2}>
                          {hint}
                        </Text>
                        {placing ? (
                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel={t('garden.cancelPlacing')}
                            onPress={onCancelPlacing}
                            hitSlop={8}
                          >
                            <GardenIcon name="close" size={16} color={palette.textMuted} />
                          </Pressable>
                        ) : null}
                      </View>
                    ) : null}
                  </View>

                  {trayOpen ? (
                    <View style={[styles.tray, { backgroundColor: palette.surface, borderColor: palette.border }]}>
                      <TurnableScroll turned={turned} horizontal contentContainerStyle={styles.trayRow}>
                        {shelf.map(({ plant, count }) => (
                          <TrayItem
                            key={`shelf-${plant.id}`}
                            plant={plant}
                            label={t('streak.shelfItem', { name: plant.name, count })}
                            caption={`${t('streak.free')} ×${count}`}
                            onPress={() => pick(plant.id, true)}
                          />
                        ))}
                        {shop.map((plant) => (
                          <TrayItem
                            key={plant.id}
                            plant={plant}
                            label={t('garden.trayItem', { name: plant.name, cost: plant.cost })}
                            cost={plant.cost}
                            disabled={bamboo < plant.cost}
                            onPress={() => pick(plant.id, false)}
                          />
                        ))}
                      </TurnableScroll>
                    </View>
                  ) : null}
                </View>
              ) : null}
            </View>

            <View
              style={[
                styles.rail,
                wide ? styles.railSide : styles.railBottom,
                { backgroundColor: palette.surface, borderColor: palette.border },
              ]}
            >
              <TurnableScroll
                turned={turned}
                horizontal={!wide}
                style={styles.fill}
                contentContainerStyle={[styles.railContent, { flexDirection: wide ? 'column' : 'row' }]}
              >
                <RailButton icon="close" label={t('garden.fullscreenClose')} onPress={onClose} />
                {upright ? (
                  <RailButton icon="turn" label={t('garden.turnView')} active={turned} onPress={() => setTurn((value) => !value)} />
                ) : null}
                <RailButton
                  icon="add"
                  label={t('garden.addItem')}
                  active={trayOpen || placing !== null}
                  onPress={() => {
                    if (placing) {
                      onCancelPlacing();
                      setTrayOpen(false);
                    } else {
                      setTrayOpen((open) => !open);
                    }
                  }}
                />
                {selected ? (
                  <>
                    <View style={[wide ? styles.dividerRow : styles.dividerColumn, { backgroundColor: palette.border }]} />
                    <RailButton icon="bigger" label={t('garden.bigger')} onPress={tools.bigger} />
                    <Text style={[styles.scale, { color: palette.textMuted }]}>{Math.round(selected.scale * 100)}%</Text>
                    <RailButton icon="smaller" label={t('garden.smaller')} onPress={tools.smaller} />
                    <RailButton icon="front" label={t('garden.toFront')} onPress={tools.front} />
                    <RailButton icon="back" label={t('garden.toBack')} onPress={tools.back} />
                    <RailButton icon="remove" label={t('garden.removeItem')} tone="danger" onPress={tools.remove} />
                  </>
                ) : null}
              </TurnableScroll>
            </View>
          </View>
        </View>
      </View>
    </Modal>
  );
}

/** What a turned list needs on the web: the browser must not try to pan it itself. */
const OWN_PANNING = Platform.OS === 'web' ? ({ touchAction: 'none' } as object) : null;
/** Movement under this many pixels is a tap on a tile, not a swipe. */
const SWIPE_SLOP = 6;

/**
 * A scrolling list that a finger can also scroll while the view is drawn turned.
 *
 * Browsers do not touch-scroll a scroller that is turned a quarter: no swipe
 * moves it, either way. So while turned on the web the list reads the swipe
 * itself. It turns the swipe back the way the garden turns drags back
 * (`sceneDelta`), scrolls to match, and glides on when the finger lifts. A tap
 * that does not move still reaches the tile under it. Upright, and in the
 * native apps, which scroll turned lists properly, it is a plain `ScrollView`.
 */
function TurnableScroll({
  turned,
  horizontal,
  style,
  contentContainerStyle,
  children,
}: {
  turned: boolean;
  horizontal: boolean;
  /** For the view around the list: `{ flex: 1 }` where it must fill its parent. */
  style?: StyleProp<ViewStyle>;
  contentContainerStyle?: StyleProp<ViewStyle>;
  children: React.ReactNode;
}) {
  const ref = useRef<ScrollViewInstance>(null);
  const own = turned && Platform.OS === 'web';
  /** Where the list is scrolled to, how long its content is, and how long it shows. */
  const at = useRef(0);
  const span = useRef({ content: 0, view: 0 });
  const from = useRef(0);
  const glide = useRef(new Animated.Value(0)).current;

  const scrollTo = (value: number) => {
    const next = Math.max(0, Math.min(span.current.content - span.current.view, value));
    at.current = next;
    ref.current?.scrollTo(horizontal ? { x: next, animated: false } : { y: next, animated: false });
  };
  const scrollToRef = useRef(scrollTo);
  scrollToRef.current = scrollTo;

  useEffect(() => {
    const id = glide.addListener(({ value }) => scrollToRef.current(value));
    return () => glide.removeListener(id);
  }, [glide]);

  const responder = useMemo(() => {
    // Along the list, in its own (turned) direction.
    const along = (dx: number, dy: number) => {
      const turnedBack = sceneDelta(dx, dy, true);
      return horizontal ? turnedBack.x : turnedBack.y;
    };
    return PanResponder.create({
      // A touch stops a glide, the way it stops any scrolling list; the tap
      // itself still goes to the tile.
      onStartShouldSetPanResponderCapture: () => {
        glide.stopAnimation();
        return false;
      },
      onMoveShouldSetPanResponderCapture: (_event, gesture: PanResponderGestureState) =>
        Math.abs(along(gesture.dx, gesture.dy)) > SWIPE_SLOP,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: () => {
        from.current = at.current;
      },
      onPanResponderMove: (_event, gesture) => scrollToRef.current(from.current - along(gesture.dx, gesture.dy)),
      onPanResponderRelease: (_event, gesture) => {
        const velocity = -along(gesture.vx, gesture.vy);
        if (Math.abs(velocity) < 0.05) return;
        glide.setValue(at.current);
        Animated.decay(glide, { velocity, deceleration: 0.997, useNativeDriver: false }).start();
      },
    });
  }, [glide, horizontal]);

  return (
    <View style={[style, own ? OWN_PANNING : null]} {...(own ? responder.panHandlers : {})}>
      <ScrollView
        ref={ref}
        horizontal={horizontal}
        scrollEnabled={!own}
        showsVerticalScrollIndicator={false}
        showsHorizontalScrollIndicator={false}
        scrollEventThrottle={16}
        onScroll={(event) => {
          const { x, y } = event.nativeEvent.contentOffset;
          at.current = horizontal ? x : y;
        }}
        onContentSizeChange={(width, height) => {
          span.current.content = horizontal ? width : height;
        }}
        onLayout={(event) => {
          const { width, height } = event.nativeEvent.layout;
          span.current.view = horizontal ? width : height;
        }}
        contentContainerStyle={contentContainerStyle}
      >
        {children}
      </ScrollView>
    </View>
  );
}

function RailButton({
  icon,
  label,
  onPress,
  active = false,
  tone = 'normal',
}: {
  icon: GardenIconName;
  label: string;
  onPress: () => void;
  active?: boolean;
  tone?: 'normal' | 'danger';
}) {
  const { palette } = useTheme();
  const colour = tone === 'danger' ? palette.danger : active ? palette.primary : palette.text;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: active }}
      onPress={onPress}
      style={({ hovered }: any) => [
        styles.railButton,
        {
          backgroundColor: active ? palette.primarySoft : hovered ? palette.surfaceAlt : 'transparent',
          borderColor: tone === 'danger' ? palette.danger : active ? palette.primary : palette.border,
        },
      ]}
    >
      <GardenIcon name={icon} size={20} color={colour} />
    </Pressable>
  );
}

function TrayItem({
  plant,
  label,
  onPress,
  cost,
  caption,
  disabled = false,
}: {
  plant: Plant;
  label: string;
  onPress: () => void;
  cost?: number;
  caption?: string;
  disabled?: boolean;
}) {
  const { palette } = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ hovered }: any) => [
        styles.trayItem,
        {
          borderColor: hovered && !disabled ? palette.textMuted : palette.border,
          backgroundColor: palette.surfaceAlt,
          opacity: disabled ? 0.45 : 1,
        },
      ]}
    >
      <PlantArt plantId={plant.id} size={40} fallbackEmoji={plant.emoji} />
      <Text style={[styles.trayName, { color: palette.text }]} numberOfLines={1}>
        {plant.name}
      </Text>
      {caption ? (
        <Text style={[styles.trayCaption, { color: palette.success }]} numberOfLines={1}>
          {caption}
        </Text>
      ) : (
        <View style={styles.trayPrice}>
          <BambooIcon size={12} />
          <Text style={[styles.trayCaption, { color: disabled ? palette.danger : palette.text }]}>{cost}</Text>
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, overflow: 'hidden' },
  fill: { flex: 1 },
  layout: { flex: 1 },
  stage: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  overlayTop: {
    position: 'absolute',
    top: spacing.sm,
    left: spacing.sm,
    right: spacing.sm,
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    zIndex: 1,
  },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
    opacity: 0.94,
  },
  hintPill: { flexShrink: 1 },
  hintText: { fontSize: 13, fontWeight: '600', flexShrink: 1 },
  tray: {
    position: 'absolute',
    left: spacing.sm,
    right: spacing.sm,
    bottom: spacing.sm,
    borderWidth: 1,
    borderRadius: radius.md,
    zIndex: 1,
  },
  trayRow: { gap: spacing.sm, padding: spacing.sm },
  trayItem: {
    width: 76,
    alignItems: 'center',
    gap: 2,
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingVertical: spacing.xs,
    paddingHorizontal: 2,
  },
  trayName: { fontSize: 11, fontWeight: '700', maxWidth: 70 },
  trayCaption: { fontSize: 11, fontWeight: '700' },
  trayPrice: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  rail: { borderWidth: 1, borderRadius: radius.md },
  // Sized so all eight buttons fit down the side of a phone held sideways
  // (390 points); a smaller phone scrolls them.
  railSide: { width: 50, marginVertical: spacing.sm, marginRight: spacing.sm },
  railBottom: { height: 50, marginHorizontal: spacing.sm, marginBottom: spacing.sm },
  railContent: { alignItems: 'center', gap: 3, padding: spacing.xs },
  railButton: {
    width: 38,
    height: 38,
    borderRadius: radius.sm,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  scale: { fontSize: 11, fontWeight: '700', minWidth: 34, textAlign: 'center' },
  dividerRow: { height: 1, width: 28, marginVertical: 1 },
  dividerColumn: { width: 1, height: 28, marginHorizontal: 1 },
});
