import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Animated,
  Pressable,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from "react-native";

import {
  fetchCollection,
  finishKaruta,
  type Card as CollectibleCard,
  type KarutaOutcome,
} from "../api/cards";
import { ApiError } from "../api/client";
import Banner from "../components/Banner";
import Button from "../components/Button";
import Card from "../components/Card";
import KanjiCard from "../components/KanjiCard";
import PageHeader from "../components/PageHeader";
import Screen from "../components/Screen";
import { useGarden } from "../context/GardenContext";
import { useI18n } from "../i18n";
import { playable, startRound, take, type RoundState } from "../lib/karuta";
import type { Level } from "../lib/memory";
import { useNavigation } from "../navigation/NavigationContext";
import { newId } from "../offline/outbox";
import { spacing, useTheme } from "../theme";
import { RARITIES, type Rarity } from "../types";

/** Cards on the table: fewer on a narrow screen, so they stay big enough to hit. */
const TABLE_NARROW = 8;
const TABLE_WIDE = 12;
const WIDE_FROM = 640;

function bestRarity(card: CollectibleCard): Rarity | null {
  for (let index = RARITIES.length - 1; index >= 0; index -= 1) {
    if ((card.owned[RARITIES[index]] ?? 0) > 0) return RARITIES[index];
  }
  return null;
}

/**
 * Karuta with your own cards (`lib/karuta.ts`). Some of your cards lie on the
 * table; a meaning or the readings of one is called, and you take it. A wrong
 * card only shakes: no points, no penalty, and the call waits. A round played
 * to the end pays the same however it went, a little more for each card whose
 * kanji you know for good, for a few rounds a day; then it is just for fun.
 */
export default function KarutaScreen() {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { navigate } = useNavigation();
  const { refresh: refreshGarden } = useGarden();
  const { width } = useWindowDimensions();
  const [cards, setCards] = useState<CollectibleCard[] | null>(null);
  const [calls, setCalls] = useState(10);
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState<RoundState | null>(null);
  const [roundId, setRoundId] = useState(newId);
  const [outcome, setOutcome] = useState<KarutaOutcome | null>(null);
  const [sending, setSending] = useState(false);
  const [shaking, setShaking] = useState<string | null>(null);
  const shake = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const controller = new AbortController();
    fetchCollection(controller.signal)
      .then((collection) => {
        setCards(collection.cards.filter((card) => bestRarity(card) !== null));
        setCalls(collection.karuta_calls ?? 10);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(err instanceof ApiError ? err.message : t("common.unknownError"));
      });
    return () => controller.abort();
  }, [t]);

  const owned = useMemo(() => playable(cards ?? [], meaningLanguage), [cards, meaningLanguage]);
  const byId = useMemo(() => new Map(owned.map((card) => [card.id, card])), [owned]);
  const tableSize = width >= WIDE_FROM ? TABLE_WIDE : TABLE_NARROW;
  const enough = owned.length >= calls;

  const deal = useCallback(() => {
    setOutcome(null);
    setError(null);
    setRoundId(newId());
    setRound(startRound(owned, { tableSize, calls, language: meaningLanguage, random: Math.random }));
  }, [owned, tableSize, calls, meaningLanguage]);

  const send = useCallback(
    async (finished: RoundState, id: string) => {
      setSending(true);
      try {
        setOutcome(await finishKaruta(id, finished.taken));
        void refreshGarden();
      } catch (err) {
        setError(err instanceof ApiError ? err.message : t("common.unknownError"));
      } finally {
        setSending(false);
      }
    },
    [refreshGarden, t],
  );

  const pick = (cardId: string) => {
    if (!round?.call) return;
    const next = take(round, cardId, owned, { language: meaningLanguage, random: Math.random });
    setRound(next.state);
    if (!next.right) {
      setShaking(cardId);
      shake.setValue(0);
      Animated.sequence([
        Animated.timing(shake, { toValue: 1, duration: 60, useNativeDriver: true }),
        Animated.timing(shake, { toValue: -1, duration: 60, useNativeDriver: true }),
        Animated.timing(shake, { toValue: 1, duration: 60, useNativeDriver: true }),
        Animated.timing(shake, { toValue: 0, duration: 60, useNativeDriver: true }),
      ]).start(() => setShaking(null));
    } else if (next.state.callsLeft === 0) {
      void send(next.state, roundId);
    }
  };

  const done = round !== null && round.callsLeft === 0;
  const cardWidth = width >= WIDE_FROM ? 92 : Math.max(64, Math.floor((width - 2 * spacing.lg - 3 * spacing.sm) / 4));

  return (
    <Screen>
      <PageHeader title={t("karuta.title")} subtitle={t("karuta.subtitle", { count: calls })} />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {cards === null && !error ? <ActivityIndicator color={palette.primary} /> : null}

      {cards !== null && !enough ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.text, { color: palette.text }]}>
              {t("karuta.notEnough", { count: calls, have: owned.length })}
            </Text>
            <View style={styles.buttons}>
              <Button label={t("karuta.toPractice")} onPress={() => navigate("decks")} />
              <Button variant="secondary" label={t("karuta.toCards")} onPress={() => navigate("cards")} />
            </View>
          </View>
        </Card>
      ) : null}

      {cards !== null && enough && round === null ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.text, { color: palette.textMuted }]}>{t("karuta.howTo")}</Text>
            <Button label={t("karuta.start")} onPress={deal} />
          </View>
        </Card>
      ) : null}

      {round && !done && round.call ? (
        <>
          <Card>
            <View style={styles.callBox} accessibilityLiveRegion="polite">
              <Text style={[styles.callKind, { color: palette.textMuted }]}>
                {round.call.kind === "meaning" ? t("karuta.callMeaning") : t("karuta.callReading")}
              </Text>
              <Text style={[styles.call, { color: palette.text }]}>{round.call.text}</Text>
              <Text style={[styles.small, { color: round.missed ? palette.warning : palette.textMuted }]}>
                {round.missed
                  ? t("karuta.missed")
                  : t("karuta.progress", { taken: round.taken.length, count: calls })}
              </Text>
            </View>
          </Card>
          <View style={styles.table}>
            {round.table.map((id) => {
              const card = byId.get(id);
              if (!card) return null;
              const moving = shaking === id;
              return (
                <Animated.View
                  key={id}
                  style={moving ? { transform: [{ translateX: shake.interpolate({ inputRange: [-1, 1], outputRange: [-6, 6] }) }] } : null}
                >
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={card.face}
                    onPress={() => pick(id)}
                    style={({ hovered }: any) => (hovered ? styles.hovered : null)}
                  >
                    <KanjiCard
                      face={card.face}
                      rarity={bestRarity(card)}
                      width={cardWidth}
                      level={Math.min(card.level ?? 0, 4) as Level}
                    />
                  </Pressable>
                </Animated.View>
              );
            })}
          </View>
        </>
      ) : null}

      {done ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.callKind, { color: palette.text }]}>{t("karuta.doneTitle")}</Text>
            <View style={styles.pile}>
              {round.taken.map((id) => {
                const card = byId.get(id);
                return card ? (
                  <KanjiCard key={id} face={card.face} rarity={bestRarity(card)} width={44} level={Math.min(card.level ?? 0, 4) as Level} />
                ) : null;
              })}
            </View>
            {sending ? <ActivityIndicator color={palette.primary} /> : null}
            {outcome ? (
              <Text style={[styles.text, { color: outcome.paid ? palette.success : palette.textMuted }]}>
                {outcome.paid
                  ? outcome.mastered
                    ? t("karuta.paidMastered", { bamboo: outcome.bamboo, mastered: outcome.mastered })
                    : t("karuta.paid", { bamboo: outcome.bamboo })
                  : t("karuta.forFun")}
              </Text>
            ) : null}
            {error && !sending ? (
              <Button label={t("karuta.retry")} variant="secondary" onPress={() => void send(round, roundId)} />
            ) : null}
            <View style={styles.actions}>
              <Button label={t("karuta.again")} onPress={deal} disabled={sending} />
              <Button label={t("karuta.toCards")} variant="secondary" onPress={() => navigate("cards")} />
            </View>
          </View>
        </Card>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  buttons: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  text: { fontSize: 15, lineHeight: 22 },
  small: { fontSize: 13, lineHeight: 19 },
  callBox: { alignItems: "center", gap: spacing.xs },
  callKind: { fontSize: 13, fontWeight: "700", letterSpacing: 0.4, textTransform: "uppercase" },
  call: { fontSize: 26, fontWeight: "700", textAlign: "center" },
  table: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: spacing.sm },
  hovered: { transform: [{ translateY: -2 }] },
  pile: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
});
