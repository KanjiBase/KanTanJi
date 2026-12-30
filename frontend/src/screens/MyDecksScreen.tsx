import React, { useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import CustomPracticeDialog from '../components/CustomPracticeDialog';
import DeckRow from '../components/DeckRow';
import DeleteDeckDialog from '../components/DeleteDeckDialog';
import Dialog from '../components/Dialog';
import LearningOrder from '../components/LearningOrder';
import LearningPrompt from '../components/LearningPrompt';
import MergeDecksDialog from '../components/MergeDecksDialog';
import OptionRow from '../components/OptionRow';
import PageBar from '../components/PageBar';
import PageHeader from '../components/PageHeader';
import ReplaceDeckDialog from '../components/ReplaceDeckDialog';
import Screen from '../components/Screen';
import Tabs from '../components/Tabs';
import TextField from '../components/TextField';
import Toggle from '../components/Toggle';
import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useDecksMerged } from '../hooks/useDecksMerged';
import { useMyDecks, type ListedDeck } from '../hooks/useMyDecks';
import { useLearning } from '../hooks/useLearning';
import { useI18n, type TranslationKey } from '../i18n';
import { isCopy, orderNames } from '../lib/deckCopies';
import { classLesson, classOrder, sharedDecks, sortDecks, type DeckSort } from '../lib/deckProgress';
import {
  activeUnits,
  beforeStart,
  isGroup,
  isLearned,
  kanjiIn,
  placeInOrder,
  unitKey,
  unitProgress,
  unitsOf,
  type Unit,
} from '../lib/deckUnits';
import { titleOf } from '../lib/languages';
import type { UnitRef } from '../lib/preferences';
import { wrappingText } from '../lib/layout';
import { useNavigation } from '../navigation/NavigationContext';
import type { RouteName } from '../navigation/routes';
import { EMPTY_SCHEDULE } from '../lib/schedule';
import type { DeckDetail } from '../types';
import { spacing, useTheme } from '../theme';

type Tab = 'mine' | 'shared';

/** The ways a deck or a word gets here. */
const ADD: { route: RouteName; title: TranslationKey; hint: TranslationKey; offline?: boolean }[] = [
  { route: 'addWord', title: 'nav.addWord', hint: 'myDecks.addWordHint', offline: true },
  { route: 'builder', title: 'deckEditor.newDeck', hint: 'myDecks.newDeckHint' },
  { route: 'import', title: 'nav.import', hint: 'myDecks.importHint' },
  { route: 'ankiImport', title: 'anki.title', hint: 'myDecks.ankiHint' },
];

/**
 * Everything about decks in one place: the learning order at the bottom of it
 * all, the learner's own decks with how much of them is known, and the shared
 * ones by where they come from. Adding, building and importing start here.
 */
export default function MyDecksScreen() {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { navigate } = useNavigation();
  const { isAuthenticated } = useAuth();
  const { isOnline } = useNetwork();
  const { classrooms, focused } = useFocus();
  const { decks, details, schedule, error: loadError, reload } = useMyDecks();
  const { autoAllowed, syncNow } = useSync();
  const mergedInto = useDecksMerged();
  const choices = useLearning();
  const { learning } = choices;
  const [tab, setTab] = useState<Tab>('mine');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<DeckSort>('order');
  const [adding, setAdding] = useState(false);
  const [practising, setPractising] = useState<UnitRef[] | null>(null);
  const [deleting, setDeleting] = useState<ListedDeck[]>([]);
  const [replacing, setReplacing] = useState<ListedDeck | null>(null);
  const [merging, setMerging] = useState<ListedDeck[] | null>(null);
  /** The decks picked to do something with together; null while none are being picked. */
  const [picked, setPicked] = useState<ReadonlySet<string> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const room = focused ?? null;
  const orderId = room ? classOrder(room) : (learning?.order?.deck_id ?? null);
  const order = (orderId && details.get(orderId)) || null;
  const library = useMemo(() => [...details.values()], [details]);
  /** Own decks KanjiBase has too. */
  const copies = useMemo(() => {
    const orders = orderNames(library);
    return new Set(library.filter((deck) => deck.is_owner && deck.kind === 'personal' && isCopy(deck, orders)).map((deck) => deck.id));
  }, [library]);

  /** Every deck there is, the parts of an order each on its own, with how much of it is known. */
  const units = useMemo(() => library.flatMap((deck) => unitsOf(deck, orderId)), [library, orderId]);
  const known = useMemo(
    () => unitProgress(units, room || !learning ? { order: null, active: null } : learning, schedule ?? EMPTY_SCHEDULE, meaningLanguage),
    [units, room, learning, schedule, meaningLanguage],
  );
  const active = useMemo(() => {
    if (room) {
      const lesson = order && classLesson(room, order);
      return new Set(order && lesson ? [unitKey({ deck_id: order.id, lesson })] : []);
    }
    return new Set(learning?.order ? activeUnits(library, learning).map((unit) => unit.key) : []);
  }, [room, order, learning, library]);
  const setActive = (unit: Unit, on: boolean) => choices.setActive(library, [unit.ref], on);

  /** The kanji the learner has been through: before the start, and in the decks they know. */
  const behind = useMemo(() => {
    if (!order) return null;
    const learned = unitsOf(order, order.id).filter((unit) => isLearned(known.get(unit.key) ?? 0));
    return new Set([...(room ? [] : beforeStart(order, learning?.order?.start)), ...learned.flatMap(kanjiIn)]);
  }, [order, known, room, learning]);

  const needle = query.trim().toLocaleLowerCase();
  const matches = (deck: ListedDeck) => !needle || titleOf(deck, meaningLanguage).toLocaleLowerCase().includes(needle);
  const mine = (decks ?? [])
    .filter((deck) => deck.is_owner && deck.id !== orderId)
    .map((deck) => {
      const detail = details.get(deck.id);
      return { ...deck, place: detail ? placeInOrder(detail, order) : null };
    });
  const shown = sortDecks(mine.filter(matches), sort);

  const behindOf = (deck: ListedDeck): string | null => {
    const kanji = details.get(deck.id)?.entries.filter((entry) => !entry.kana).map((entry) => entry.kanji) ?? [];
    if (!behind || deck.id === orderId || kanji.length === 0) return null;
    return t('myDecks.behind', { count: kanji.filter((one) => behind.has(one)).length, kanji: kanji.length });
  };
  const open = (deck: ListedDeck) =>
    deck.is_owner && deck.kind === 'personal' && isOnline ? navigate('deckEditor', { deckId: deck.id }) : navigate('deck', { deckId: deck.id });
  const chosen = shown.filter((deck) => picked?.has(deck.id));
  const refsOf = (some: ListedDeck[]): UnitRef[] => some.map((deck) => ({ deck_id: deck.id, lesson: null }));
  const allActive = chosen.length > 0 && chosen.every((deck) => active.has(deck.id));
  const togglePick = (id: string) =>
    setPicked((now) => {
      const next = new Set(now);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const bar = picked ? (
    <PageBar label={t('myDecks.picked', { count: chosen.length })}>
      <Button size="sm" label={t('myDecks.practiseTogether')} disabled={chosen.length === 0} onPress={() => setPractising(refsOf(chosen))} />
      {room ? null : (
        <Button
          size="sm"
          variant="secondary"
          label={t(allActive ? 'myDecks.learnNot' : 'myDecks.learnThese')}
          disabled={chosen.length === 0}
          onPress={() => choices.setActive(library, refsOf(chosen), !allActive)}
        />
      )}
      <Button
        size="sm"
        variant="secondary"
        label={t('merge.open')}
        disabled={!isOnline || chosen.length < 2 || chosen.some((deck) => deck.kind !== 'personal')}
        onPress={() => setMerging(chosen)}
      />
      <Button size="sm" variant="danger" label={t('common.delete')} disabled={!isOnline || chosen.length === 0} onPress={() => remove(chosen)} />
      <Button size="sm" variant="ghost" label={t('common.done')} onPress={() => setPicked(null)} />
    </PageBar>
  ) : null;
  const remove = (some: ListedDeck[]) => {
    setError(null);
    setNotice(null);
    setDeleting(some);
  };
  const practise = (deck: ListedDeck) => (
    <Button size="sm" variant="secondary" label={t('myDecks.practise')} onPress={() => setPractising([{ deck_id: deck.id, lesson: null }])} />
  );
  const learnIt = (deck: ListedDeck) => {
    const [unit] = units.filter((one) => one.deck.id === deck.id);
    return room || !unit ? null : (
      <Toggle
        on={active.has(unit.key)}
        label={t('myDecks.learning')}
        accessibilityLabel={t('myDecks.learningOf', { name: titleOf(deck, meaningLanguage) })}
        onChange={(on) => setActive(unit, on)}
      />
    );
  };
  const group = (deck: DeckDetail, texts: { kicker: string; hint: string; note?: string }) => (
    <LearningOrder
      key={deck.id}
      order={deck}
      units={unitsOf(deck, orderId)}
      known={known}
      active={active}
      start={room || deck.id !== orderId ? null : (learning?.order?.start ?? null)}
      room={room}
      {...texts}
      onActive={setActive}
      onPractise={(unit) => setPractising([unit.ref])}
      onOpen={(unit) => navigate('deck', { deckId: unit.ref.deck_id, lesson: unit.ref.lesson })}
    />
  );

  return (
    <Screen footer={tab === 'mine' ? bar : null}>
      <PageHeader
        title={t('nav.myDecks')}
        subtitle={t('myDecks.subtitle')}
        inline
        action={
          isAuthenticated ? (
            <Button size="sm" label={`+ ${t('myDecks.add')}`} accessibilityLabel={t('myDecks.add')} onPress={() => setAdding(true)} />
          ) : (
            <Button size="sm" label={t('nav.signIn')} onPress={() => navigate('login', { redirectTo: 'myDecks' })} />
          )
        }
      />
      {(error ?? loadError) ? <Banner tone="error">{error ?? loadError}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      <Tabs<Tab>
        tabs={[
          { value: 'mine', label: t('myDecks.mine') },
          { value: 'shared', label: t('myDecks.shared') },
        ]}
        selected={tab}
        onSelect={setTab}
      />

      {decks === null || focused === undefined || learning === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : tab === 'mine' ? (
        <>
          {schedule ? <LearningPrompt learning={choices} decks={library} schedule={schedule} /> : null}
          {order
            ? group(
                order,
                room
                  ? { kicker: t('myDecks.orderOfClass', { name: room.name }), hint: t('myDecks.classOrderHint') }
                  : { kicker: t('myDecks.order'), hint: t('myDecks.orderHint'), note: t('myDecks.changeInSettings') },
              )
            : null}
          {!order && room ? (
            <Card>
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('myDecks.classNoOrder')}</Text>
            </Card>
          ) : null}
          <Text style={[styles.heading, { color: palette.text }]}>{t('myDecks.yours')}</Text>
          {mine.length === 0 ? (
            <Card>
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('myDecks.none')}</Text>
            </Card>
          ) : (
            <View style={styles.toolbar}>
              <View style={styles.search}>
                <TextField
                  value={query}
                  onChangeText={setQuery}
                  placeholder={t('practice.searchDecks')}
                  accessibilityLabel={t('practice.searchDecks')}
                  autoCorrect={false}
                  style={styles.searchInput}
                />
              </View>
              <OptionRow<DeckSort>
                size="sm"
                selected={sort}
                onSelect={setSort}
                choices={[
                  { value: 'order', label: t('myDecks.sortOrder') },
                  { value: 'practised', label: t('myDecks.sortPractised') },
                  { value: 'progress', label: t('myDecks.sortProgress') },
                  { value: 'name', label: t('myDecks.sortName') },
                ]}
              />
              {isAuthenticated && !picked ? <Button size="sm" variant="ghost" label={t('myDecks.pick')} onPress={() => setPicked(new Set())} /> : null}
            </View>
          )}
          {mine.length > 0 && shown.length === 0 ? (
            <Text style={[styles.muted, { color: palette.textMuted }]}>{t('deckEditor.noMatch')}</Text>
          ) : null}
          {shown.map((deck) => (
            <DeckRow
              key={deck.id}
              deck={deck}
              tags={[t(deck.kind === 'custom' ? 'deckEditor.kindBuilt' : 'deckEditor.kindImported'), ...(copies.has(deck.id) ? [t('kbCopy.mark')] : [])]}
              behind={behindOf(deck)}
              onOpen={() => open(deck)}
              picked={picked?.has(deck.id)}
              onPick={picked ? () => togglePick(deck.id) : undefined}
            >
              {picked ? null : (
                <>
                  {practise(deck)}
                  {learnIt(deck)}
                  {copies.has(deck.id) ? (
                    <Button size="sm" variant="ghost" label={t('kbCopy.open')} disabled={!isOnline} onPress={() => setReplacing(deck)} />
                  ) : null}
                  {deck.kind === 'custom' ? (
                    <Button size="sm" variant="ghost" label={t('common.edit')} disabled={!isOnline} onPress={() => navigate('builder', { editDeckId: deck.id })} />
                  ) : null}
                  <Button size="sm" variant="danger" label={t('common.delete')} disabled={!isOnline} onPress={() => remove([deck])} />
                </>
              )}
            </DeckRow>
          ))}
        </>
      ) : (
        sharedDecks(decks, classrooms ?? []).map((source) => (
          <View key={source.classroom?.id ?? String(source.kanjibase)} style={styles.group}>
            <Text style={[styles.heading, { color: palette.text }]}>
              {source.kanjibase
                ? t('nav.kanjibase')
                : source.classroom
                  ? t('myDecks.fromClass', { name: source.classroom.name })
                  : t('myDecks.fromOthers')}
            </Text>
            {source.kanjibase ? (
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('myDecks.kanjibaseHint')}</Text>
            ) : null}
            {sortDecks(source.decks, 'name').map((deck) => {
              const detail = details.get(deck.id);
              if (detail && isGroup(detail)) {
                return group(detail, {
                  kicker: t(deck.id === orderId ? 'myDecks.order' : 'myDecks.otherOrder'),
                  hint: t('decks.lessonCount', { count: deck.lesson_count ?? 0 }),
                });
              }
              return (
              <DeckRow
                key={deck.id}
                deck={deck}
                tags={[
                  ...(deck.id === orderId ? [t('myDecks.following')] : []),
                  ...(deck.lesson_count ? [t('decks.lessonCount', { count: deck.lesson_count })] : []),
                ]}
                behind={behindOf(deck)}
                onOpen={() => open(deck)}
              >
                {practise(deck)}
                {learnIt(deck)}
              </DeckRow>
              );
            })}
          </View>
        ))
      )}

      <Dialog visible={adding} title={t('myDecks.add')} onClose={() => setAdding(false)}>
        {ADD.map(({ route, title, hint, offline }) => (
          <View key={route} style={styles.choice}>
            <Button
              variant="secondary"
              label={t(title)}
              disabled={!isOnline && !offline}
              onPress={() => {
                setAdding(false);
                navigate(route);
              }}
            />
            <Text style={[styles.muted, { color: palette.textMuted }]}>{t(hint)}</Text>
          </View>
        ))}
      </Dialog>
      <CustomPracticeDialog visible={practising !== null} decks={practising ?? undefined} onClose={() => setPractising(null)} />
      <DeleteDeckDialog
        decks={deleting}
        onClose={() => setDeleting([])}
        onError={setError}
        onDeleted={(gone) => {
          setNotice(t('decks.deleted', { title: gone.map((deck) => deck.title).join(', ') }));
          setPicked(null);
          // Asked again: decks built from this one alone went with it.
          void reload();
        }}
      />
      {replacing ? (
        <ReplaceDeckDialog
          deck={replacing}
          decks={library}
          others={mine.filter((deck) => deck.kind === 'personal' && deck.id !== replacing.id)}
          choosesDecks={room === null}
          onClose={() => setReplacing(null)}
          onReplaced={(into, learn) => {
            mergedInto(library, { gone: [replacing.id], into, learn });
            setNotice(t('kbCopy.done', { title: replacing.title }));
            setReplacing(null);
            void reload();
            if (autoAllowed) void syncNow();
          }}
        />
      ) : null}
      {merging ? (
        <MergeDecksDialog
          decks={merging}
          onClose={() => setMerging(null)}
          onMerged={(into, title) => {
            mergedInto(library, { gone: merging.map((deck) => deck.id), into: [{ deck_id: into, lesson: null }] });
            setMerging(null);
            setPicked(null);
            setNotice(t('merge.done', { title }));
            void reload();
            if (autoAllowed) void syncNow();
          }}
        />
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  heading: { fontSize: 20, fontWeight: '700' },
  muted: { fontSize: 14, lineHeight: 21 },
  group: { gap: spacing.md },
  toolbar: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  search: { ...wrappingText(240) },
  searchInput: { paddingVertical: spacing.sm },
  choice: { gap: spacing.xs },
});
