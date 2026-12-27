import React, { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import { useFocus } from '../context/FocusContext';
import { useNetwork } from '../context/NetworkContext';
import { useI18n } from '../i18n';
import { beforeStart, kanjiIn, kanjiOf, startUnit, suggestedStart, unitsOf, unitTitle } from '../lib/deckUnits';
import { titleOf } from '../lib/languages';
import type { ActiveDecksChoice, OrderChoice } from '../lib/preferences';
import type { Schedule } from '../lib/schedule';
import { radius, spacing, useTheme } from '../theme';
import type { DeckDetail, PublicClass } from '../types';
import Banner from './Banner';
import Button from './Button';
import Checkbox from './Checkbox';
import Dialog from './Dialog';
import SearchSelect from './SearchSelect';
import TextField from './TextField';

type Props = {
  visible: boolean;
  decks: DeckDetail[];
  schedule: Schedule;
  onClose: () => void;
  onDecide: (order: OrderChoice, active: ActiveDecksChoice) => void;
};

/** What stands for "no order, only decks of my own". */
const OWN = '*own';

/**
 * Asked once: the order to learn in and the kanji to start from, or the decks
 * to learn without an order. Changing it later is in Settings, behind a warning.
 */
export default function OrderSetup({ visible, ...props }: Props) {
  const { t } = useI18n();
  return (
    <Dialog visible={visible} wide title={t('order.title')} subtitle={t('order.subtitle')} onClose={props.onClose}>
      {visible ? <Steps {...props} /> : null}
    </Dialog>
  );
}

function Steps({ decks, schedule, onClose, onDecide }: Omit<Props, 'visible'>) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const orders = decks.filter((deck) => (deck.lessons ?? []).length > 0);
  const [chosen, setChosen] = useState<string | null>(orders.find((deck) => deck.kind === 'library')?.id ?? null);
  const [step, setStep] = useState<'order' | 'start'>('order');
  const [start, setStart] = useState<string | null>(null);
  const [shownDeck, setShownDeck] = useState<string | null>(null);
  const [typed, setTyped] = useState('');
  const [own, setOwn] = useState<string[]>([]);
  const { isOnline } = useNetwork();
  const { setFocus, refresh } = useFocus();
  //-- The course's guided class, offered to follow from the start.
  const [guided, setGuided] = useState<PublicClass | null>(null);
  const [follow, setFollow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  const order = decks.find((deck) => deck.id === chosen) ?? null;
  const orderId = order?.kind === 'library' ? order.id : null;
  useEffect(() => {
    setGuided(null);
    if (!orderId || !isOnline) return;
    const controller = new AbortController();
    // Without the list there is simply nothing to offer; the order is chosen all the same.
    teaching
      .listPublicClasses(controller.signal)
      .then((offered) => setGuided(offered.find((room) => room.ordering?.deck_id === orderId) ?? null))
      .catch(() => undefined);
    return () => controller.abort();
  }, [orderId, isOnline]);
  const units = useMemo(() => (order ? unitsOf(order, order.id) : []), [order]);
  const shown = units.find((unit) => unit.key === shownDeck) ?? (order ? startUnit(order, start) : null);
  const before = order ? beforeStart(order, start).size : 0;

  const next = () => {
    if (order) setStart(suggestedStart(order, schedule, meaningLanguage));
    setShownDeck(null);
    setStep('start');
  };
  const finish = async () => {
    if (order && guided && follow) {
      setBusy(true);
      setFailed(null);
      try {
        if (!guided.joined) await teaching.enrolInPublicClass(guided.id);
        await teaching.setClassStart(guided.id, start ? { character: start } : {});
        await refresh();
        setFocus(guided.id);
      } catch (err) {
        setFailed(err instanceof ApiError ? err.message : t('common.unknownError'));
        return;
      } finally {
        setBusy(false);
      }
    }
    if (order) {
      const first = startUnit(order, start);
      onDecide({ deck_id: order.id, start }, { decks: first ? [first.ref] : [] });
    } else {
      onDecide({ deck_id: null }, { decks: own.map((deck_id) => ({ deck_id, lesson: null })) });
    }
    onClose();
  };
  const type = (text: string) => {
    setTyped(text);
    const kanji = [...text.trim()][0];
    if (!order || !kanji || !kanjiOf(order).includes(kanji)) return;
    setStart(kanji);
    setShownDeck(null);
  };

  const hint = [styles.hint, { color: palette.textMuted }];
  const option = (key: string, title: string, about: string) => (
    <Pressable
      key={key}
      accessibilityRole="radio"
      accessibilityLabel={title}
      aria-checked={chosen === key}
      onPress={() => setChosen(key)}
      style={[
        styles.option,
        {
          borderColor: chosen === key ? palette.primary : palette.border,
          backgroundColor: chosen === key ? palette.primarySoft : palette.surface,
        },
      ]}
    >
      <Text style={[styles.optionTitle, { color: palette.text }]}>{title}</Text>
      <Text style={hint}>{about}</Text>
    </Pressable>
  );

  if (step === 'order') {
    return (
      <>
        {orders.map((deck) =>
          option(
            deck.id,
            titleOf(deck, meaningLanguage),
            t('order.about', { decks: (deck.lessons ?? []).length, kanji: kanjiOf(deck).length }),
          ),
        )}
        {option(OWN, t('order.none'), t('order.noneHint'))}
        <View style={styles.footer}>
          <Button variant="secondary" label={t('order.later')} onPress={onClose} />
          <Button label={t('common.next')} disabled={chosen === null} onPress={next} />
        </View>
      </>
    );
  }

  return (
    <>
      {order && shown ? (
        <>
          <Text style={[styles.optionTitle, { color: palette.text }]}>{t('order.whereStart')}</Text>
          <Text style={hint}>{t('order.whereStartHint')}</Text>
          <View style={styles.pickers}>
            <View style={styles.picker}>
              <SearchSelect
                label={t('order.startDeck')}
                multiple={false}
                options={units.map((unit) => ({ value: unit.key, label: unitTitle(unit, meaningLanguage) }))}
                selected={[shown.key]}
                onChange={([key]) => {
                  const unit = units.find((one) => one.key === key);
                  if (!unit) return;
                  setShownDeck(unit.key);
                  setStart(kanjiIn(unit)[0] ?? null);
                  setTyped('');
                }}
                placeholder={t('ownDecks.choose')}
                searchPlaceholder={t('practice.searchDecks')}
                noMatches={t('deckEditor.noMatch')}
              />
            </View>
            <View style={styles.picker}>
              <TextField label={t('order.typeKanji')} value={typed} onChangeText={type} autoCorrect={false} maxLength={8} />
            </View>
          </View>
          <View style={styles.grid} accessibilityRole="radiogroup" accessibilityLabel={t('order.startKanji')}>
            {kanjiIn(shown).map((kanji) => (
              <Pressable
                key={kanji}
                accessibilityRole="radio"
                accessibilityLabel={kanji}
                aria-checked={start === kanji}
                onPress={() => setStart(kanji)}
                style={[
                  styles.kanji,
                  {
                    borderColor: start === kanji ? palette.primary : palette.border,
                    backgroundColor: start === kanji ? palette.primary : palette.surface,
                  },
                ]}
              >
                <Text style={[styles.kanjiText, { color: start === kanji ? palette.primaryText : palette.text }]}>{kanji}</Text>
              </Pressable>
            ))}
          </View>
          <Text style={[styles.summary, { color: palette.text }]}>
            {before > 0 ? t('order.before', { kanji: start ?? '', count: before }) : t('order.fromBeginning')}
          </Text>
          {guided ? (
            <Pressable
              accessibilityRole="checkbox"
              accessibilityLabel={t('order.followGuided')}
              aria-checked={follow}
              onPress={() => setFollow(!follow)}
              style={styles.check}
            >
              <Checkbox state={follow ? 'checked' : 'unchecked'} />
              <View style={styles.follow}>
                <Text style={[styles.checkText, { color: palette.text }]}>{t('order.followGuided')}</Text>
                <Text style={hint}>{t('order.followGuidedHint')}</Text>
              </View>
            </Pressable>
          ) : null}
        </>
      ) : (
        <>
          <Text style={[styles.optionTitle, { color: palette.text }]}>{t('order.whichDecks')}</Text>
          {decks.map((deck) => {
            const on = own.includes(deck.id);
            return (
              <Pressable
                key={deck.id}
                accessibilityRole="checkbox"
                accessibilityLabel={titleOf(deck, meaningLanguage)}
                aria-checked={on}
                onPress={() => setOwn(on ? own.filter((id) => id !== deck.id) : [...own, deck.id])}
                style={styles.check}
              >
                <Checkbox state={on ? 'checked' : 'unchecked'} />
                <Text style={[styles.checkText, { color: palette.text }]}>{titleOf(deck, meaningLanguage)}</Text>
              </Pressable>
            );
          })}
        </>
      )}
      {failed ? <Banner tone="error">{failed}</Banner> : null}
      <View style={styles.footer}>
        <Button variant="secondary" label={t('common.back')} disabled={busy} onPress={() => setStep('order')} />
        <Button label={t('order.start')} loading={busy} onPress={() => void finish()} />
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  hint: { fontSize: 14, lineHeight: 20 },
  option: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.xs },
  optionTitle: { fontSize: 16, fontWeight: '700' },
  summary: { fontSize: 15, lineHeight: 22 },
  pickers: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  picker: { flexGrow: 1, flexShrink: 0, flexBasis: 240, maxWidth: '100%' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  kanji: { width: 42, height: 42, borderWidth: 1, borderRadius: radius.sm, alignItems: 'center', justifyContent: 'center' },
  kanjiText: { fontSize: 22 },
  check: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.xs },
  checkText: { fontSize: 15, flexShrink: 1 },
  follow: { flexShrink: 1, gap: 2 },
  footer: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'flex-end', gap: spacing.sm },
});
