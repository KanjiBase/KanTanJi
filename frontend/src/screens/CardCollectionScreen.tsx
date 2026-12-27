import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";

import {
  cachedCollection,
  claimPracticeCards,
  claimSets,
  combineCards,
  fetchCollection,
  keepCollection,
  type Card as CollectibleCard,
  type CardCollection,
  type CardSet,
  type ClaimedCard,
  type ClaimedTier,
  type Wish,
  SET_TIERS,
} from "../api/cards";
import { ApiError } from "../api/client";
import { chestName, listChests, type ChestType } from "../api/garden";
import Banner from "../components/Banner";
import Button from "../components/Button";
import Card from "../components/Card";
import { cardDrops, DropGrid } from "../components/ChestDialog";
import ChestShop from "../components/ChestShop";
import Dialog from "../components/Dialog";
import KanjiCard, { MASTERED } from "../components/KanjiCard";
import OptionRow from "../components/OptionRow";
import PageHeader from "../components/PageHeader";
import Screen from "../components/Screen";
import TextField from "../components/TextField";
import { RARITY_COLORS, RARITY_KEYS } from "../components/rarity";
import { useGarden } from "../context/GardenContext";
import { useAuth } from "../context/AuthContext";
import { useNetwork } from "../context/NetworkContext";
import { useSync } from "../context/SyncContext";
import { useNavigation } from "../navigation/NavigationContext";
import { useI18n, type TranslationKey } from "../i18n";
import type { Level } from "../lib/memory";
import { radius, spacing, useTheme } from "../theme";
import { RARITIES, type Rarity } from "../types";

type Show = "all" | "owned" | "missing" | "combinable" | "learned";

/** The group of cards no course teaches any more; no set key looks like it. */
const RETIRED_GROUP = " retired";

/** Cards drawn before "show more": a whole library can hold hundreds of kanji. */
const PAGE = 120;

/** The rarest rarity a card has a copy of, or null for one not collected. */
function bestRarity(card: CollectibleCard): Rarity | null {
  for (let index = RARITIES.length - 1; index >= 0; index -= 1) {
    if ((card.owned[RARITIES[index]] ?? 0) > 0) return RARITIES[index];
  }
  return null;
}

function copies(card: CollectibleCard): number {
  return Object.values(card.owned).reduce(
    (sum, count) => sum + (count ?? 0),
    0,
  );
}

/**
 * Copies that combine for this card. A device copy from before the server
 * said so per card has the collection's count, which was then everyone's.
 */
function needOf(card: CollectibleCard, collectionNeed: number): number {
  return card.combine_need ?? collectionNeed;
}

function levelOfCard(card: CollectibleCard): Level {
  return Math.min(Math.max(card.level ?? 0, 0), MASTERED) as Level;
}

/** Some rarity (below the top one) has enough copies to combine. */
function combinable(card: CollectibleCard, collectionNeed: number): boolean {
  const need = needOf(card, collectionNeed);
  return RARITIES.slice(0, -1).some(
    (rarity) => (card.owned[rarity] ?? 0) >= need,
  );
}

function readingsOf(card: CollectibleCard): string {
  return [...card.onyomi, ...card.kunyomi].join("・");
}

/**
 * The card collection: every kanji there is to collect, the ones you have in
 * the colour of the rarest copy, the rest as outlines. Cards come from chests;
 * here the chests waiting (every finished practice gives one) are opened, a
 * card chest can be bought, and copies of one rarity combined into one of the
 * next. Practice earns cards too (a common card of a kanji for every ten right
 * answers on its words, counted on the server once practice syncs), claimed
 * here and shown as a chest shows what came out of it.
 *
 * Offline it shows the copy kept on the device (every sync refreshes it), to
 * look through and search; opening chests, claiming and combining wait for a
 * connection, because the server does them.
 */
export default function CardCollectionScreen() {
  const { user } = useAuth();
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();
  const { isOnline } = useNetwork();
  const { version } = useSync();
  const { pending, refresh: refreshGarden } = useGarden();
  const { navigate } = useNavigation();
  /** Set tiers just paid, on show; null while none are. */
  const [paid, setPaid] = useState<ClaimedTier[] | null>(null);
  const [claimingSets, setClaimingSets] = useState(false);
  const [chestTypes, setChestTypes] = useState<ChestType[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    listChests(controller.signal)
      .then((list) => setChestTypes(list.chests))
      .catch(() => setChestTypes([]));
    return () => controller.abort();
  }, []);
  const [collection, setCollection] = useState<CardCollection | null>(null);
  /** The cards just claimed for practice, on show; null while none are. */
  const [claimed, setClaimed] = useState<ClaimedCard[] | null>(null);
  const [claiming, setClaiming] = useState(false);
  const [claimNote, setClaimNote] = useState<string | null>(null);
  /** When the copy shown offline was saved. */
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [show, setShow] = useState<Show>("all");
  const [limit, setLimit] = useState(PAGE);
  const [openId, setOpenId] = useState<string | null>(null);

  const load = useCallback(
    (signal?: AbortSignal) =>
      // Falls back to the device's copy when the server cannot be reached.
      fetchCollection(signal)
        .then((fresh) => {
          setCollection(fresh);
          setError(null);
        })
        .catch((err) => {
          if (signal?.aborted) return;
          setError(
            err instanceof ApiError && err.isNetworkError
              ? t("cards.notSaved")
              : err instanceof ApiError
                ? err.message
                : t("common.unknownError"),
          );
        }),
    [t],
  );

  // Again on reconnecting, so the page does not stay on the offline copy, and
  // after every sync, which may have brought cards earned by practice.
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, isOnline, version]);

  /** Every card practice has earned, added to the collection and shown. */
  const claim = async () => {
    if (claiming) return;
    setClaiming(true);
    setClaimNote(null);
    try {
      const cards = await claimPracticeCards();
      if (cards.length) setClaimed(cards);
      else setClaimNote(t("cards.practiceNothing"));
      await load();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : t("common.unknownError"),
      );
    } finally {
      setClaiming(false);
    }
  };

  useEffect(() => {
    if (isOnline || !collection) {
      setSavedAt(null);
      return;
    }
    let live = true;
    void cachedCollection().then((copy) => {
      if (live) setSavedAt(copy?.savedAt ?? null);
    });
    return () => {
      live = false;
    };
  }, [isOnline, collection]);

  const need = collection?.combine_count ?? 3;
  const meaningOf = useCallback(
    (card: CollectibleCard) =>
      card.meanings[meaningLanguage] ?? "",
    [meaningLanguage],
  );
  const cards = collection?.cards ?? [];
  const counts = useMemo(
    () => ({
      all: cards.length,
      owned: cards.filter((card) => copies(card) > 0).length,
      missing: cards.filter((card) => copies(card) === 0).length,
      combinable: cards.filter((card) => combinable(card, need)).length,
      learned: cards.filter((card) => levelOfCard(card) > 0).length,
    }),
    [cards, need],
  );
  const perRarity = useMemo(
    () =>
      RARITIES.map((rarity) => ({
        rarity,
        count: cards.reduce((sum, card) => sum + (card.owned[rarity] ?? 0), 0),
      })),
    [cards],
  );

  const needle = query.trim().toLocaleLowerCase();
  const shown = cards.filter((card) => {
    if (show === "owned" && copies(card) === 0) return false;
    if (show === "missing" && copies(card) > 0) return false;
    if (show === "combinable" && !combinable(card, need)) return false;
    if (show === "learned" && levelOfCard(card) === 0) return false;
    if (!needle) return true;
    return (
      card.face.includes(needle) ||
      Object.values(card.meanings).some((meaning) =>
        meaning.toLocaleLowerCase().includes(needle),
      ) ||
      [...card.onyomi, ...card.kunyomi].some((reading) =>
        reading.includes(needle),
      )
    );
  });
  const visible = shown.slice(0, limit);
  // Grouped by set (the course that teaches the kanji), in order.
  const setsByKey = useMemo(
    () => new Map((collection?.sets ?? []).map((set) => [set.key, set])),
    [collection],
  );
  const groups = useMemo(() => {
    const out: {
      key: string;
      name: string;
      set: CardSet | null;
      cards: CollectibleCard[];
    }[] = [];
    for (const card of visible) {
      const key = card.in_pool
        ? (card.set_key ?? card.set ?? "")
        : RETIRED_GROUP;
      const lesson = card.lesson_names?.[language] ?? card.lesson ?? null;
      const name = !card.in_pool
        ? t("cards.retired")
        : [card.set ?? t("cards.otherSet"), lesson]
            .filter(Boolean)
            .join(" › ");
      const group = out.find((item) => item.key === key);
      if (group) group.cards.push(card);
      else
        out.push({ key, name, set: setsByKey.get(key) ?? null, cards: [card] });
    }
    return out;
  }, [visible, t, language, setsByKey]);

  /** Every set tier reached, paid: chests land among those waiting to be opened. */
  const claimSetRewards = async () => {
    if (claimingSets) return;
    setClaimingSets(true);
    try {
      const claimedTiers = await claimSets();
      if (claimedTiers.length) setPaid(claimedTiers);
      await Promise.all([load(), refreshGarden()]);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : t("common.unknownError"),
      );
    } finally {
      setClaimingSets(false);
    }
  };

  const opened = cards.find((card) => card.id === openId) ?? null;
  /**
   * A card as combining left it; its set is kept from the list (the pool's).
   * The device's copy follows, so it is right offline before the next sync.
   */
  const replace = (card: CollectibleCard) => {
    if (!collection) return;
    const next = collection.cards.map((item) =>
      item.id === card.id ? { ...card, set: item.set } : item,
    );
    const updated = {
      ...collection,
      cards: next,
      collected: next.filter((item) => item.in_pool && copies(item) > 0)
        .length,
    };
    setCollection(updated);
    if (user) void keepCollection(updated, user.id);
  };

  return (
    <Screen>
      <PageHeader
        title={t("cards.title")}
        subtitle={t("cards.subtitle", { count: need })}
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {!isOnline && collection ? (
        <Banner>
          {savedAt
            ? t("cards.offline", {
                date: new Date(savedAt).toLocaleString(
                  language === "cs" ? "cs-CZ" : "en-GB",
                  { dateStyle: "medium", timeStyle: "short" },
                ),
              })
            : t("cards.offlineNoDate")}
        </Banner>
      ) : null}
      {collection === null && !error ? (
        <ActivityIndicator color={palette.primary} />
      ) : null}

      {collection ? (
        <>
          <Card>
            <View style={styles.block}>
              <View style={styles.summary}>
                <View style={styles.grow}>
                  <Text style={[styles.big, { color: palette.text }]}>
                    {t("cards.collected", {
                      collected: collection.collected,
                      total: collection.total,
                    })}
                  </Text>
                  <View
                    style={[
                      styles.bar,
                      { backgroundColor: palette.surfaceAlt },
                    ]}
                  >
                    <View
                      style={[
                        styles.barFill,
                        {
                          backgroundColor: palette.primary,
                          width: `${collection.total ? (100 * collection.collected) / collection.total : 0}%`,
                        },
                      ]}
                    />
                  </View>
                </View>
                <View style={styles.rarities}>
                  {perRarity.map(({ rarity, count }) => (
                    <View
                      key={rarity}
                      style={[
                        styles.rarityCount,
                        { borderColor: RARITY_COLORS[rarity] },
                      ]}
                    >
                      <Text
                        style={[styles.small, { color: palette.textMuted }]}
                      >
                        {t(RARITY_KEYS[rarity])}
                      </Text>
                      <Text style={[styles.count, { color: palette.text }]}>
                        {count}
                      </Text>
                    </View>
                  ))}
                </View>
              </View>
              {collection.wanted ? (
                <WantedCard
                  wish={collection.wanted}
                  meaning={meaningOf(collection.wanted.card)}
                />
              ) : null}
              <PracticeCards
                waiting={
                  (collection.practice_waiting ?? 0) +
                  (collection.wanted?.ready ? 1 : 0)
                }
                every={collection.practice_every ?? 10}
                coming={pending.practices}
                isOnline={isOnline}
                busy={claiming}
                note={claimNote}
                onClaim={() => void claim()}
              />
              <View
                style={[
                  styles.practice,
                  { borderColor: palette.border, backgroundColor: palette.surfaceAlt },
                ]}
              >
                <KanjiCard face="札" rarity="epic" width={40} />
                <View style={styles.practiceText}>
                  <Text style={[styles.practiceName, { color: palette.text }]}>
                    {t("karuta.title")}
                  </Text>
                  <Text style={[styles.small, { color: palette.textMuted }]}>
                    {t("karuta.teaser", { count: collection.karuta_calls ?? 10 })}
                  </Text>
                </View>
                <Button
                  size="sm"
                  label={t("karuta.play")}
                  disabled={!isOnline}
                  onPress={() => navigate("karuta")}
                />
              </View>
              <ChestShop
                show={(chest) => Boolean(chest.drops.cards)}
                onOpened={() => void load()}
              />
            </View>
          </Card>

          <View style={styles.toolbar}>
            <View style={styles.search}>
              <TextField
                value={query}
                onChangeText={(text) => {
                  setQuery(text);
                  setLimit(PAGE);
                }}
                placeholder={t("cards.search")}
                accessibilityLabel={t("cards.search")}
                autoCorrect={false}
                style={styles.searchInput}
              />
            </View>
            <View style={styles.filters}>
              <OptionRow<Show>
                size="sm"
                selected={show}
                onSelect={(value) => {
                  setShow(value);
                  setLimit(PAGE);
                }}
                choices={[
                  {
                    value: "all",
                    label: `${t("cards.showAll")} · ${counts.all}`,
                  },
                  {
                    value: "owned",
                    label: `${t("cards.showOwned")} · ${counts.owned}`,
                  },
                  {
                    value: "missing",
                    label: `${t("cards.showMissing")} · ${counts.missing}`,
                  },
                  {
                    value: "combinable",
                    label: `${t("cards.showCombinable")} · ${counts.combinable}`,
                  },
                  {
                    value: "learned",
                    label: `${t("cards.showLearned")} · ${counts.learned}`,
                  },
                ]}
              />
            </View>
          </View>

          {shown.length === 0 ? (
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {cards.length ? t("cards.noMatch") : t("cards.empty")}
            </Text>
          ) : null}

          {groups.map((group) => (
            <View key={group.key} style={styles.block}>
              {groups.length > 1 || group.set ? (
                <SetHeader
                  name={group.name}
                  set={group.set}
                  canClaim={isOnline}
                  busy={claimingSets}
                  onClaim={() => void claimSetRewards()}
                />
              ) : null}
              <View style={styles.grid}>
                {group.cards.map((card) => {
                  const best = bestRarity(card);
                  const total = copies(card);
                  return (
                    <Pressable
                      key={card.id}
                      accessibilityRole="button"
                      accessibilityLabel={t("cards.cardLabel", {
                        kanji: card.face,
                        meaning: meaningOf(card),
                        state: [
                          best ? t(RARITY_KEYS[best]) : t("cards.notCollected"),
                          ...(levelOfCard(card)
                            ? [t(`memory.level${levelOfCard(card)}` as TranslationKey)]
                            : []),
                        ].join(", "),
                      })}
                      onPress={() => setOpenId(card.id)}
                      style={({ hovered }: any) => [
                        styles.tile,
                        hovered ? styles.hovered : null,
                      ]}
                    >
                      <KanjiCard
                        face={card.face}
                        rarity={best}
                        width={84}
                        caption={meaningOf(card)}
                        level={levelOfCard(card)}
                        detail={readingsOf(card)}
                      />
                      {total > 1 ? (
                        <View
                          style={[
                            styles.badge,
                            { backgroundColor: palette.text },
                          ]}
                        >
                          <Text
                            style={[
                              styles.badgeText,
                              { color: palette.background },
                            ]}
                          >
                            ×{total}
                          </Text>
                        </View>
                      ) : null}
                      {combinable(card, need) ? (
                        <View
                          style={[
                            styles.combineBadge,
                            { backgroundColor: palette.primary },
                          ]}
                        >
                          <Text
                            style={[
                              styles.badgeText,
                              { color: palette.primaryText },
                            ]}
                          >
                            ↑
                          </Text>
                        </View>
                      ) : null}
                    </Pressable>
                  );
                })}
              </View>
            </View>
          ))}

          {shown.length > visible.length ? (
            <View style={styles.more}>
              <Button
                variant="secondary"
                label={t("cards.showMore", {
                  count: shown.length - visible.length,
                })}
                onPress={() => setLimit(limit + PAGE)}
              />
            </View>
          ) : null}
        </>
      ) : null}

      <CardDialog
        card={opened}
        need={need}
        meaning={opened ? meaningOf(opened) : ""}
        canCombine={isOnline}
        onChange={replace}
        onClose={() => setOpenId(null)}
      />

      <Dialog
        visible={claimed !== null}
        title={t("cards.practiceTitle")}
        subtitle={
          claimed
            ? t("cards.practiceClaimed", {
                count: claimed.reduce((sum, item) => sum + item.count, 0),
              })
            : undefined
        }
        onClose={() => setClaimed(null)}
        footer={
          <Button label={t("common.close")} onPress={() => setClaimed(null)} />
        }
      >
        {claimed ? <DropGrid drops={cardDrops(claimed, meaningLanguage)} /> : null}
      </Dialog>

      <Dialog
        visible={paid !== null}
        title={t("cards.setsPaidTitle")}
        onClose={() => setPaid(null)}
        footer={<Button label={t("common.close")} onPress={() => setPaid(null)} />}
      >
        <View style={styles.rows}>
          {(paid ?? []).map((item) => {
            const chest = chestTypes.find((type) => type.id === item.chest);
            return (
              <View
                key={`${item.set.key}|${item.tier}`}
                style={[styles.row, { borderColor: palette.border }]}
              >
                <TierStamp tier={item.tier} reached />
                <View style={styles.rowText}>
                  <Text style={[styles.reading, { color: palette.text }]}>
                    {[item.set.course, item.set.lesson_names[language] ?? item.set.lesson]
                      .filter(Boolean)
                      .join(" › ")}
                  </Text>
                  <Text style={[styles.small, { color: palette.textMuted }]}>
                    {t(TIER_KEYS[item.tier])}
                    {" · "}
                    {item.chest
                      ? t("cards.setsPaidChest", {
                          count: item.count,
                          chest: chest ? chestName(chest, language) : item.chest,
                        })
                      : t("cards.setsPaidStamp")}
                  </Text>
                </View>
              </View>
            );
          })}
        </View>
      </Dialog>
    </Screen>
  );
}

/**
 * Cards earned by practice: the rule, how many are waiting, and the button
 * that claims them. Laid out like a chest of `ChestShop` beside it.
 */
function PracticeCards({
  waiting,
  every,
  coming,
  isOnline,
  busy,
  note,
  onClaim,
}: {
  waiting: number;
  every: number;
  /** Practice still in the device's queue: it counts once it syncs. */
  coming: number;
  isOnline: boolean;
  busy: boolean;
  note: string | null;
  onClaim: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View
      style={[
        styles.practice,
        { borderColor: palette.border, backgroundColor: palette.surfaceAlt },
      ]}
    >
      <KanjiCard face="練" rarity="common" width={40} />
      <View style={styles.practiceText}>
        <Text style={[styles.practiceName, { color: palette.text }]}>
          {t("cards.practiceTitle")}
        </Text>
        <Text style={[styles.small, { color: palette.textMuted }]}>
          {t("cards.practiceRule", { count: every })}
        </Text>
        {waiting > 0 ? (
          <Text style={[styles.waiting, { color: palette.success }]}>
            {t("cards.practiceWaiting", { count: waiting })}
          </Text>
        ) : (
          <Text style={[styles.small, { color: palette.textMuted }]}>
            {t("cards.practiceNone")}
          </Text>
        )}
        {coming > 0 ? (
          <Text style={[styles.small, { color: palette.textMuted }]}>
            {t("cards.practiceComing", { count: coming })}
          </Text>
        ) : null}
        {!isOnline ? (
          <Text style={[styles.small, { color: palette.warning }]}>
            {t("cards.practiceNeedsConnection")}
          </Text>
        ) : null}
        {note ? (
          <Text style={[styles.small, { color: palette.textMuted }]}>
            {note}
          </Text>
        ) : null}
      </View>
      <Button
        size="sm"
        label={t("cards.practiceClaim")}
        loading={busy}
        disabled={!isOnline || waiting === 0}
        onPress={onClaim}
      />
    </View>
  );
}

const TIER_KEYS = {
  gathered: "cards.tierGathered",
  polished: "cards.tierPolished",
  mastered: "cards.tierMastered",
} as const satisfies Record<CardSet["claimed"][number], TranslationKey>;

const TIER_MARKS = { gathered: "集", polished: "輝", mastered: "極" } as const;
const TIER_COLORS = {
  gathered: RARITY_COLORS.common,
  polished: RARITY_COLORS.rare,
  mastered: RARITY_COLORS.legendary,
} as const;

/** A tier's stamp: filled once reached. */
function TierStamp({
  tier,
  reached,
}: {
  tier: CardSet["claimed"][number];
  reached: boolean;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const color = TIER_COLORS[tier];
  return (
    <View
      accessibilityLabel={`${t(TIER_KEYS[tier])}: ${reached ? t("cards.tierReached") : t("cards.tierNotYet")}`}
      style={[
        styles.stamp,
        {
          borderColor: reached ? color : palette.border,
          backgroundColor: reached ? color : "transparent",
        },
      ]}
    >
      <Text
        style={[
          styles.stampText,
          { color: reached ? "#FFFFFF" : palette.textMuted },
        ]}
      >
        {TIER_MARKS[tier]}
      </Text>
    </View>
  );
}

/**
 * A lesson's set over its cards: how many are collected, its three tiers as
 * stamps, and a button when a tier is reached and not paid yet.
 */
function SetHeader({
  name,
  set,
  canClaim,
  busy,
  onClaim,
}: {
  name: string;
  set: CardSet | null;
  canClaim: boolean;
  busy: boolean;
  onClaim: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.setHeader}>
      <Text style={[styles.label, styles.setName, { color: palette.textMuted }]}>
        {name}
      </Text>
      {set ? (
        <>
          <Text style={[styles.small, { color: palette.textMuted }]}>
            {t("cards.setProgress", { owned: set.owned, total: set.total })}
          </Text>
          <View style={styles.stamps}>
            {SET_TIERS.map((tier) => (
              <TierStamp
                key={tier}
                tier={tier}
                reached={set.claimed.includes(tier) || set.ready.includes(tier)}
              />
            ))}
          </View>
          {set.ready.length ? (
            <Button
              size="sm"
              label={t("cards.setClaim")}
              loading={busy}
              disabled={!canClaim}
              onPress={onClaim}
            />
          ) : null}
        </>
      ) : null}
    </View>
  );
}

/** Today's wanted card: practising its words today earns it, rare. */
function WantedCard({ wish, meaning }: { wish: Wish; meaning: string }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const shown = Math.min(wish.progress, wish.need);
  return (
    <View
      style={[
        styles.practice,
        { borderColor: RARITY_COLORS[wish.rarity], backgroundColor: palette.surfaceAlt },
      ]}
    >
      <KanjiCard
        face={wish.card.face}
        rarity={wish.claimed ? wish.rarity : null}
        width={48}
      />
      <View style={styles.practiceText}>
        <Text style={[styles.practiceName, { color: palette.text }]}>
          {t("cards.wantedTitle", { kanji: wish.card.face })}
        </Text>
        {meaning ? (
          <Text style={[styles.small, { color: palette.textMuted }]}>{meaning}</Text>
        ) : null}
        <Text
          style={[
            wish.ready || wish.claimed ? styles.waiting : styles.small,
            { color: wish.ready || wish.claimed ? palette.success : palette.textMuted },
          ]}
        >
          {wish.claimed
            ? t("cards.wantedClaimed")
            : wish.ready
              ? t("cards.wantedReady")
              : t("cards.wantedRule", { count: shown, need: wish.need })}
        </Text>
        <View style={[styles.bar, { backgroundColor: palette.surface }]}>
          <View
            style={[
              styles.barFill,
              {
                backgroundColor: RARITY_COLORS[wish.rarity],
                width: `${(100 * shown) / wish.need}%`,
              },
            ]}
          />
        </View>
      </View>
    </View>
  );
}

/** One card: what it is, the copies at each rarity, and combining them. */
function CardDialog({
  card,
  need,
  meaning,
  canCombine,
  onChange,
  onClose,
}: {
  card: CollectibleCard | null;
  need: number;
  meaning: string;
  /** Combining happens on the server: offline the buttons wait. */
  canCombine: boolean;
  onChange: (card: CollectibleCard) => void;
  onClose: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [busy, setBusy] = useState<Rarity | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setNotice(null);
    setError(null);
  }, [card?.id]);

  if (!card) return null;
  const best = bestRarity(card);
  const level = levelOfCard(card);
  const cardNeed = needOf(card, need);

  const combine = async (rarity: Rarity) => {
    setBusy(rarity);
    setError(null);
    setNotice(null);
    try {
      const result = await combineCards(card.id, rarity);
      onChange(result.card);
      setNotice(
        t("cards.made", {
          rarity: t(RARITY_KEYS[result.made]),
          kanji: card.face,
        }),
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : t("common.unknownError"),
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <Dialog
      visible
      title={card.face}
      subtitle={meaning}
      onClose={onClose}
      footer={
        <Button
          label={t("common.close")}
          variant="secondary"
          onPress={onClose}
        />
      }
    >
      <View style={styles.dialogBody}>
        <View style={styles.dialogTop}>
          <KanjiCard
            face={card.face}
            rarity={best}
            width={110}
            level={level}
            detail={readingsOf(card)}
          />
          <View style={styles.grow}>
            {card.onyomi.length ? (
              <Text style={[styles.reading, { color: palette.text }]}>
                <Text style={{ color: palette.textMuted }}>
                  {t("import.edit.onShort")}{" "}
                </Text>
                {card.onyomi.join(", ")}
              </Text>
            ) : null}
            {card.kunyomi.length ? (
              <Text style={[styles.reading, { color: palette.text }]}>
                <Text style={{ color: palette.textMuted }}>
                  {t("import.edit.kunShort")}{" "}
                </Text>
                {card.kunyomi.join(", ")}
              </Text>
            ) : null}
            <Text style={[styles.small, { color: palette.textMuted }]}>
              {card.in_pool ? (card.set ?? "") : t("cards.retiredHint")}
            </Text>
            {!best ? (
              <Text style={[styles.small, { color: palette.textMuted }]}>
                {t("cards.notYet")}
              </Text>
            ) : null}
            <Text style={[styles.small, { color: palette.text }]}>
              {level
                ? t("cards.known", {
                    level: t(`memory.level${level}` as TranslationKey),
                  })
                : t("cards.notKnown")}
            </Text>
            {level >= MASTERED ? (
              <Text style={[styles.small, { color: palette.success }]}>
                {t("cards.masteredPerk", { count: cardNeed })}
              </Text>
            ) : null}
          </View>
        </View>

        {notice ? <Banner tone="success">{notice}</Banner> : null}
        {error ? <Banner tone="error">{error}</Banner> : null}
        {!canCombine && combinable(card, cardNeed) ? (
          <Text style={[styles.small, { color: palette.warning }]}>
            {t("cards.combineNeedsConnection")}
          </Text>
        ) : null}

        <View style={styles.rows}>
          {RARITIES.map((rarity, index) => {
            const count = card.owned[rarity] ?? 0;
            const top = index === RARITIES.length - 1;
            return (
              <View
                key={rarity}
                style={[styles.row, { borderColor: palette.border }]}
              >
                <View
                  style={[
                    styles.pill,
                    { backgroundColor: RARITY_COLORS[rarity] },
                  ]}
                >
                  <Text style={styles.pillText}>{t(RARITY_KEYS[rarity])}</Text>
                </View>
                <Text
                  style={[
                    styles.rowCount,
                    { color: count ? palette.text : palette.textMuted },
                  ]}
                >
                  ×{count}
                </Text>
                <View style={styles.rowText}>
                  {!top ? (
                    <Text style={[styles.small, { color: palette.textMuted }]}>
                      {t("cards.towardsNext", {
                        count: Math.min(count, cardNeed),
                        need: cardNeed,
                        next: t(RARITY_KEYS[RARITIES[index + 1]]),
                      })}
                    </Text>
                  ) : null}
                </View>
                {!top && count >= cardNeed ? (
                  <Button
                    size="sm"
                    label={t("cards.combine", { count: cardNeed })}
                    disabled={busy !== null || !canCombine}
                    loading={busy === rarity}
                    onPress={() => void combine(rarity)}
                  />
                ) : null}
              </View>
            );
          })}
        </View>
      </View>
    </Dialog>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  practice: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  practiceText: { flex: 1, minWidth: 140, gap: 2 },
  practiceName: { fontSize: 16, fontWeight: "700" },
  waiting: { fontSize: 13, lineHeight: 19, fontWeight: "700" },
  summary: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.lg,
  },
  grow: { flex: 1, minWidth: 160, gap: spacing.xs },
  big: { fontSize: 18, fontWeight: "700" },
  bar: { height: 8, borderRadius: radius.pill, overflow: "hidden" },
  barFill: { height: 8, borderRadius: radius.pill },
  rarities: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
    flexShrink: 1,
    maxWidth: "100%",
  },
  rarityCount: {
    borderWidth: 2,
    borderRadius: radius.md,
    paddingVertical: 4,
    paddingHorizontal: spacing.sm,
    alignItems: "center",
    flexGrow: 1,
    minWidth: 68,
  },
  // Lets the chips wrap within the page instead of running past its edge.
  filters: { flexShrink: 1, minWidth: 0, maxWidth: "100%" },
  count: { fontSize: 16, fontWeight: "800" },
  toolbar: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.md,
  },
  search: { flexGrow: 1, flexBasis: 240 },
  searchInput: { paddingVertical: spacing.sm },
  label: {
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 0.4,
    textTransform: "uppercase",
  },
  muted: { fontSize: 14, lineHeight: 21 },
  small: { fontSize: 13, lineHeight: 19 },
  // Centred, so the space a row of cards leaves over is split on both sides
  // instead of gathering on the right.
  grid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: spacing.md,
  },
  tile: { borderRadius: radius.md },
  hovered: { transform: [{ translateY: -2 }] },
  badge: {
    position: "absolute",
    bottom: -6,
    right: -6,
    borderRadius: radius.pill,
    paddingHorizontal: 6,
    paddingVertical: 1,
  },
  combineBadge: {
    position: "absolute",
    top: -6,
    right: -6,
    width: 20,
    height: 20,
    borderRadius: 10,
    alignItems: "center",
    justifyContent: "center",
  },
  badgeText: { fontSize: 11, fontWeight: "800" },
  more: { alignItems: "center" },
  setHeader: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.sm,
  },
  setName: { flexShrink: 1 },
  stamps: { flexDirection: "row", gap: 4 },
  stamp: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 1.5,
    alignItems: "center",
    justifyContent: "center",
  },
  stampText: { fontSize: 12, fontWeight: "700" },
  dialogBody: { gap: spacing.lg },
  dialogTop: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.lg,
  },
  reading: { fontSize: 16 },
  rows: { gap: spacing.sm },
  rowText: { flex: 1, minWidth: 0 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    borderBottomWidth: 1,
    paddingBottom: spacing.sm,
  },
  pill: {
    borderRadius: radius.pill,
    paddingVertical: 3,
    paddingHorizontal: spacing.md,
    minWidth: 92,
    alignItems: "center",
  },
  pillText: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "800",
    letterSpacing: 0.6,
    textTransform: "uppercase",
  },
  rowCount: { fontSize: 16, fontWeight: "800", minWidth: 32 },
});
