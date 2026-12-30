import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { compareWithKanjiBase, replaceByKanjiBase } from '../api/decks';
import { useDeckUsage } from '../hooks/useDeckUsage';
import { useWordLookup } from '../hooks/useWordLookup';
import { useI18n, type TranslationKey } from '../i18n';
import { decisionOf, type CopyExtra, type CopyFound, type CopyText, type Place } from '../lib/deckCopies';
import { unitKey, unitsOf, unitTitle } from '../lib/deckUnits';
import { usageLines } from '../lib/deckUsage';
import { titleOf } from '../lib/languages';
import type { UnitRef } from '../lib/preferences';
import { foundMeaning } from '../lib/words';
import { spacing, useTheme } from '../theme';
import type { DeckDetail, DeckMeta } from '../types';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import { FoundWordRow } from './KanjiBaseWords';
import OptionRow from './OptionRow';
import SearchSelect from './SearchSelect';
import TextField from './TextField';
import Toggle from './Toggle';

const PLACES: { to: Exclude<Place['to'], 'link'>; label: TranslationKey }[] = [
  { to: 'new', label: 'kbCopy.toNew' },
  { to: 'deck', label: 'kbCopy.toDeck' },
  { to: 'drop', label: 'kbCopy.drop' },
];
/** Words or differences listed until all are asked for. */
const SHOWN = 30;

type Props = {
  deck: DeckMeta;
  /** Every deck on the device, to name the ones of the order. */
  decks: DeckDetail[];
  /** Own imported decks the extra words can go to. */
  others: DeckMeta[];
  /** Whether the learner says what they learn; in a class, the class does. */
  choosesDecks: boolean;
  onClose: () => void;
  onReplaced: (units: UnitRef[], learn: UnitRef[]) => void;
};

/**
 * Gives an own deck up for KanjiBase's of the same words. The learner says
 * where the words only theirs has go, and can see first which of their texts
 * KanjiBase's replaces.
 */
export default function ReplaceDeckDialog({ deck, decks, others, choosesDecks, onClose, onReplaced }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [found, setFound] = useState<CopyFound | null>(null);
  const [learn, setLearn] = useState<ReadonlySet<string>>(new Set());
  const [places, setPlaces] = useState<Record<string, Place>>({});
  const [newTitle, setNewTitle] = useState(() => t('kbCopy.extraTitle', { title: deck.title }).slice(0, 64));
  const [target, setTarget] = useState<string | null>(null);
  const [linking, setLinking] = useState<CopyExtra | null>(null);
  const [showing, setShowing] = useState(false);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fail = (err: unknown) => setError(err instanceof ApiError ? err.message : t('common.unknownError'));
  const usage = useDeckUsage([deck.id], fail);

  useEffect(() => {
    let cancelled = false;
    compareWithKanjiBase(deck.id)
      .then((answer) => {
        if (cancelled) return;
        setFound(answer);
        setLearn(new Set(answer.units.filter((unit) => unit.suggested).map(unitKey)));
      })
      .catch((err) => !cancelled && fail(err));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deck.id]);

  const names = useMemo(() => {
    const order = decks.find((one) => one.id === found?.order);
    return {
      order: order ? titleOf(order, meaningLanguage) : 'KanjiBase',
      units: new Map(order ? unitsOf(order, order.id).map((unit) => [unit.key, unitTitle(unit, meaningLanguage)]) : []),
    };
  }, [decks, found, meaningLanguage]);
  const meaning = (meanings: Record<string, string>) => meanings[meaningLanguage] || Object.values(meanings).join(' · ');
  const text = [styles.hint, { color: palette.textMuted }];
  const heading = [styles.heading, { color: palette.text }];

  const extras = found?.extras ?? [];
  const has = (to: Place['to']) => Object.values(places).some((place) => place.to === to);
  const decision = found ? decisionOf(extras, places, { newTitle, deckId: target }) : null;
  const undecided = extras.filter((word) => !places[word.id]).length;
  const lost = usage ? usageLines(usage, t, true) : [];

  const go = async () => {
    if (!found || !decision) return;
    setBusy(true);
    setError(null);
    try {
      await replaceByKanjiBase(deck.id, decision);
      const units = found.units.map(({ deck_id, lesson }): UnitRef => ({ deck_id, lesson }));
      onReplaced(units, choosesDecks ? units.filter((unit) => learn.has(unitKey(unit))) : []);
    } catch (err) {
      fail(err);
      setBusy(false);
    }
  };

  const side = (label: string, one: CopyText) => (
    <Text style={text}>
      {label}: {[one.title, one.reading, meaning(one.meanings)].filter(Boolean).join(' · ')}
    </Text>
  );

  return (
    <Dialog
      wide
      visible
      title={t('kbCopy.title', { title: deck.title })}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button label={t('kbCopy.replace')} loading={busy} disabled={!decision || usage === null || !found?.order} onPress={() => void go()} />
        </>
      }
    >
      {error ? <Banner tone="error">{error}</Banner> : null}
      {!found && !error ? <ActivityIndicator color={palette.primary} /> : null}
      {found ? (
        <>
          <Text style={text}>{t('kbCopy.summary', { matched: found.matched, total: found.total, order: names.order })}</Text>

          <Text style={heading}>{t('kbCopy.units')}</Text>
          {found.units.map((unit) => {
            const key = unitKey(unit);
            const name = names.units.get(key) ?? names.order;
            return (
              <View key={key} style={styles.row}>
                <View style={styles.grow}>
                  <Text style={[styles.name, { color: palette.text }]}>{name}</Text>
                  <Text style={text}>{t('kbCopy.unitWords', { words: unit.words, of: unit.of })}</Text>
                </View>
                {choosesDecks ? (
                  <Toggle
                    on={learn.has(key)}
                    label={t('myDecks.learning')}
                    accessibilityLabel={t('myDecks.learningOf', { name })}
                    onChange={(on) => setLearn((now) => new Set(on ? [...now, key] : [...now].filter((one) => one !== key)))}
                  />
                ) : null}
              </View>
            );
          })}

          {extras.length ? (
            <>
              <Text style={heading}>{t('kbCopy.extras', { count: extras.length })}</Text>
              <Text style={text}>{t('kbCopy.extrasHint')}</Text>
              {extras.length > 1 ? (
                <View style={styles.row}>
                  <Text style={text}>{t('kbCopy.allTo')}</Text>
                  {PLACES.map(({ to, label }) => (
                    <Button
                      key={to}
                      size="sm"
                      variant="secondary"
                      label={t(label)}
                      accessibilityLabel={`${t('kbCopy.allTo')} ${t(label)}`}
                      onPress={() => setPlaces(Object.fromEntries(extras.map((word) => [word.id, { to }])))}
                    />
                  ))}
                </View>
              ) : null}
              {(all ? extras : extras.slice(0, SHOWN)).map((word) => {
                const place = places[word.id];
                return (
                  <View key={word.id} style={styles.extra} testID={`extra-${word.surface}`}>
                    <Text style={[styles.name, { color: palette.text }]}>
                      {[word.surface, word.reading === word.surface ? '' : word.reading, meaning(word.meanings)].filter(Boolean).join(' · ')}
                    </Text>
                    <OptionRow<Place['to']>
                      size="sm"
                      selected={(place?.to ?? '') as Place['to']}
                      onSelect={(to) => (to === 'link' ? setLinking(word) : setPlaces({ ...places, [word.id]: { to } }))}
                      choices={[
                        ...PLACES.map(({ to, label }) => ({ value: to as Place['to'], label: t(label) })),
                        ...(word.linked ? [] : [{ value: 'link' as const, label: place?.to === 'link' ? t('kbCopy.linkedTo', { name: place.name }) : t('kbCopy.link') }]),
                      ]}
                    />
                  </View>
                );
              })}
              {extras.length > SHOWN && !all ? <Button size="sm" variant="ghost" label={t('import.edit.showAll', { count: extras.length })} onPress={() => setAll(true)} /> : null}
              {has('new') ? <TextField label={t('kbCopy.newName')} value={newTitle} onChangeText={setNewTitle} maxLength={64} /> : null}
              {has('deck') ? (
                <SearchSelect
                  label={t('move.to')}
                  options={others.map((one) => ({ value: one.id, label: one.title }))}
                  selected={target ? [target] : []}
                  onChange={([value]) => setTarget(value ?? null)}
                  placeholder={t('kbCopy.whichDeck')}
                  searchPlaceholder={t('practice.searchDecks')}
                  noMatches={t('deckEditor.noMatch')}
                />
              ) : null}
              {undecided ? <Text style={text}>{t('kbCopy.undecided', { count: undecided })}</Text> : null}
            </>
          ) : (
            <Text style={text}>{t('kbCopy.noExtras')}</Text>
          )}

          {found.differences.length ? (
            <>
              <View style={styles.row}>
                <Button
                  size="sm"
                  variant="secondary"
                  label={t(showing ? 'kbCopy.hideDifferences' : 'kbCopy.showDifferences', { count: found.differences.length })}
                  onPress={() => setShowing(!showing)}
                />
              </View>
              {showing ? (
                <>
                  <Text style={text}>{t('kbCopy.differencesHint')}</Text>
                  {found.differences.map((one, index) => (
                    <View key={index} style={styles.extra}>
                      {side(t('kbCopy.yours'), one.mine)}
                      {side('KanjiBase', one.theirs)}
                    </View>
                  ))}
                </>
              ) : null}
            </>
          ) : (
            <Text style={text}>{t('kbCopy.noDifferences')}</Text>
          )}
          <Text style={text}>{t('kbCopy.kept')}</Text>
          {lost.length ? <Banner tone="error">{lost.join('\n')}</Banner> : null}
        </>
      ) : null}
      {linking ? (
        <PickWord
          word={linking}
          onClose={() => setLinking(null)}
          onPick={(id, name) => {
            setPlaces({ ...places, [linking.id]: { to: 'link', id, name } });
            setLinking(null);
          }}
        />
      ) : null}
    </Dialog>
  );
}

/** Which of KanjiBase's words an extra one is. */
function PickWord({ word, onPick, onClose }: { word: CopyExtra; onPick: (id: string, name: string) => void; onClose: () => void }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [query, setQuery] = useState(word.surface);
  const lookup = useWordLookup(query);
  return (
    <Dialog visible title={t('linkWord.title', { word: word.surface })} subtitle={t('kbCopy.linkHint')} onClose={onClose} footer={<Button variant="secondary" label={t('common.cancel')} onPress={onClose} />}>
      <TextField value={query} onChangeText={setQuery} accessibilityLabel={t('kbCopy.searchKanjiBase')} placeholder={t('kbCopy.searchKanjiBase')} autoCorrect={false} />
      {lookup.words.map((one) => (
        <FoundWordRow
          key={one.kb_entity_id}
          word={one}
          selected={false}
          onPress={() => onPick(one.kb_entity_id, [one.surface, foundMeaning(one, meaningLanguage)?.text].filter(Boolean).join(' · '))}
        />
      ))}
      {lookup.status === 'done' && lookup.words.length === 0 ? <Text style={[styles.hint, { color: palette.textMuted }]}>{t('rows.noMatch')}</Text> : null}
    </Dialog>
  );
}

const styles = StyleSheet.create({
  heading: { fontSize: 16, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 21, flexShrink: 1 },
  name: { fontSize: 15, fontWeight: '600', lineHeight: 22 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  grow: { flex: 1, minWidth: 160 },
  extra: { gap: spacing.xs },
});
