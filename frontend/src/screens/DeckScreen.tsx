import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { WordDetails } from '../components/AboutWordCard';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Dialog from '../components/Dialog';
import EditWordButton, { GuessedFurigana } from '../components/EditWordButton';
import KanjiBaseLink from '../components/KanjiBaseLink';
import PageBar from '../components/PageBar';
import PageHeader from '../components/PageHeader';
import RichText from '../components/RichText';
import RowActions from '../components/RowActions';
import RowsPage, { useRows } from '../components/RowsPage';
import Screen from '../components/Screen';
import StarButton from '../components/StarButton';
import { Tag } from '../components/TaskCard';
import { useMyDecks } from '../hooks/useMyDecks';
import { useStartPlan } from '../hooks/useStartPlan';
import { useI18n, type TranslationKey } from '../i18n';
import { deckRows, knowledgeOf } from '../lib/deckRows';
import { unitsOf, unitTitle } from '../lib/deckUnits';
import { kanjibaseKanjiUrl } from '../lib/kanjibase';
import { titleOf } from '../lib/languages';
import { aboutWord } from '../lib/wordAbout';
import { DEFAULT_MODE } from '../exercises/registry';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import MyDecksScreen from './MyDecksScreen';

type Props = { deckId?: string; lesson?: string | null };

/** A deck to look at, a word or a kanji to a row: a deck of an order, a shared one, or one built from others. */
const WORD = 'word:';

export default function DeckScreen({ deckId, lesson = null }: Props) {
  return deckId ? <Shown deckId={deckId} lesson={lesson} /> : <MyDecksScreen />;
}

function Shown({ deckId, lesson }: { deckId: string; lesson: string | null }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { navigate } = useNavigation();
  const { details, decks, schedule } = useMyDecks();
  const startPlan = useStartPlan();
  const deck = details.get(deckId);
  const meta = decks?.find((one) => one.id === deckId);
  const known = useMemo(() => knowledgeOf(schedule), [schedule]);
  const rows = useMemo(
    () => (deck ? deckRows(deck, lesson, meaningLanguage, known) : { words: [], kanji: [] }),
    [deck, lesson, meaningLanguage, known],
  );
  const state = useRows(rows);
  const [open, setOpen] = useState<number | null>(null);
  const row = open === null ? undefined : state.shown[open];
  useEffect(() => setOpen(null), [state.tab]);
  // Its words come with the next sync.
  if (!deck) {
    return (
      <Screen>
        <PageHeader title={meta ? titleOf(meta, meaningLanguage) : t('nav.myDecks')} action={<Button variant="secondary" label={t('myDecks.all')} onPress={() => navigate('myDecks')} />} />
        {decks === null || schedule === null ? <ActivityIndicator color={palette.primary} /> : <Banner>{t('practice.notAvailableOffline')}</Banner>}
      </Screen>
    );
  }
  const unit = lesson === null ? undefined : unitsOf(deck, deck.id).find((one) => one.ref.lesson === lesson);
  const word = row?.ref?.startsWith(WORD) ? deck.entries.flatMap((entry) => entry.vocab).find((one) => one.id === row.ref!.slice(WORD.length)) : undefined;
  const about = word ? aboutWord(word, meaningLanguage) : null;

  return (
    <>
      <RowsPage
        state={state}
        filters={['all', 'new']}
        onOpen={(one) => setOpen(state.shown.indexOf(one))}
        header={
          <PageHeader
            title={unit ? unitTitle(unit, meaningLanguage) : titleOf(deck, meaningLanguage)}
            subtitle={unit ? titleOf(deck, meaningLanguage) : undefined}
            action={
              <View style={styles.row}>
                <Button
                  label={t('myDecks.practise')}
                  onPress={() => startPlan({ exercises: [DEFAULT_MODE], decks: [{ deck_id: deckId, lesson }], count: 10 })}
                />
                <Button variant="secondary" label={t('myDecks.all')} onPress={() => navigate('myDecks')} />
              </View>
            }
          />
        }
        footer={
          state.chosen.length ? (
            <PageBar label={t('rows.picked', { count: state.chosen.length })}>
              <RowActions rows={state.chosen} onDone={() => state.setPicked(new Set())} />
              <Button size="sm" variant="ghost" label={t('rows.pickNone')} onPress={() => state.setPicked(new Set())} />
            </PageBar>
          ) : null
        }
      />
      <Dialog
        visible={row !== undefined}
        title={row?.title ?? ''}
        subtitle={open === null ? undefined : t('rows.placeOf', { at: open + 1, count: state.shown.length })}
        onClose={() => setOpen(null)}
        headerAction={row?.ref ? <StarButton item={row.ref} name={row.title} /> : undefined}
        footer={
          <>
            <Button variant="secondary" label={t('rows.previous')} disabled={!open} onPress={() => setOpen(open! - 1)} />
            <Button variant="secondary" label={t('common.next')} disabled={open === null || open >= state.shown.length - 1} onPress={() => setOpen(open! + 1)} />
            <Button label={t('common.done')} onPress={() => setOpen(null)} />
          </>
        }
      >
        {row ? (
          <>
            <Text style={[styles.reading, { color: palette.textMuted }]}>{row.reading}</Text>
            <RichText text={row.meaning || '—'} size={20} weight="600" />
            {row.kanji ? (
              <Text style={[styles.reading, { color: palette.textMuted }]}>
                {t(state.tab === 'kanji' ? 'rows.itsWords' : 'rows.underKanji', { kanji: row.kanji })}
              </Text>
            ) : null}
            <View style={styles.row}>
              <Tag label={row.level === null ? t('rows.neverPractised') : t(`memory.level${row.level}` as TranslationKey)} />
              {row.part ? <Tag label={row.part} /> : null}
              {state.tab === 'kanji' ? <KanjiBaseLink url={kanjibaseKanjiUrl(row.title)} label={t('rows.openInKanjiBase', { name: row.title })} /> : null}
              {word ? <EditWordButton word={word} /> : null}
            </View>
            {word ? <GuessedFurigana word={word} /> : null}
            {about ? <WordDetails about={about} /> : null}
          </>
        ) : null}
      </Dialog>
    </>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  reading: { fontSize: 15, lineHeight: 22 },
});
