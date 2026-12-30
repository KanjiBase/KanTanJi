import * as Clipboard from 'expo-clipboard';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { analyzeText } from '../api/analyze';
import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import KanjiBaseWords from '../components/KanjiBaseWords';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import SearchSelect from '../components/SearchSelect';
import TextField from '../components/TextField';
import WordPairings from '../components/WordPairings';
import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { usePreference } from '../hooks/usePreference';
import { useWordLookup } from '../hooks/useWordLookup';
import { useWordPairings } from '../hooks/useWordPairings';
import { useI18n } from '../i18n';
import { takeTexts } from '../lib/incomingText';
import { languageName } from '../lib/languages';
import { romajiToKana } from '../lib/romaji';
import { cleanText, isPassage, meaningToSend, surfaceOfTango, tangoOf, targetDecks, wordProblem, wordsOf, type FoundWord } from '../lib/words';
import { analyzeOffline } from '../offline/analyzer';
import { cachedDeckList, getOfflineDeck, offlineDecks } from '../offline/cache';
import { containsKanji, normaliseReading } from '../offline/kana';
import { newId, type OutboxOp } from '../offline/outbox';
import { addWord, queuedWords } from '../offline/words';
import { radius, spacing, useTheme } from '../theme';
import type { DeckMeta } from '../types';

const NEW_DECK = 'new';

/**
 * A word met somewhere else, into a deck of the learner's own.
 *
 * The word is looked up in KanjiBase, and where it is there the learner takes
 * its text or keeps their own. It is queued like practice, so it can be added
 * with no connection.
 */
export default function AddWordScreen() {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { user } = useAuth();
  const { isOnline } = useNetwork();
  const { version, autoAllowed, syncNow } = useSync();
  const [remembered, remember] = usePreference('words');
  const pairings = useWordPairings();

  const [passage, setPassage] = useState<{ text: string; words: string[] | null } | null>(null);
  const [word, setWord] = useState('');
  // `null`: not typed, so the dictionary's reading shows.
  const [typedReading, setTypedReading] = useState<string | null>(null);
  const [meaning, setMeaning] = useState('');
  // What was picked of KanjiBase's: `undefined` until then (the exact match applies), `null` for none.
  const [picked, setPicked] = useState<FoundWord | null | undefined>(undefined);
  const [kbChoice, setKbChoice] = useState<'replace' | 'keep' | null>(null);
  // Off for every word: what is suggested becomes public.
  const [suggest, setSuggest] = useState(false);

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [queue, setQueue] = useState<OutboxOp[]>([]);
  const [deckId, setDeckId] = useState<string | null>(null);
  const [newTitle, setNewTitle] = useState<string | null>(null);
  const [known, setKnown] = useState<Set<string>>(new Set());

  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const surface = word.trim();
  const lookup = useWordLookup(surface);
  const match = picked === undefined ? lookup.words.find((one) => one.exact) ?? null : picked;
  const choice = kbChoice ?? remembered?.kb_choice ?? 'replace';
  const theirs = match !== null && choice === 'replace' ? match : null;
  const reading = typedReading ?? match?.reading ?? lookup.readings[0]?.reading ?? '';

  // --- the decks --------------------------------------------------------
  useEffect(() => {
    let cancelled = false;
    void queuedWords().then((ops) => !cancelled && setQueue(ops));
    void cachedDeckList().then(async (kept) => {
      const list = kept ?? (await listDecks().catch(() => []));
      if (!cancelled) setDecks(list);
    });
    return () => {
      cancelled = true;
    };
  }, [version, user?.id]);

  const targets = useMemo(() => targetDecks(decks ?? [], queue), [decks, queue]);
  const settled = decks !== null && remembered !== undefined;
  const chosen =
    deckId ?? targets.find((deck) => deck.id === remembered?.deck_id)?.id ?? (settled && targets.length === 0 ? NEW_DECK : null);
  const target = targets.find((deck) => deck.id === chosen) ?? null;
  const title = newTitle ?? t('addWord.myWords');

  useEffect(() => {
    let cancelled = false;
    setKnown(new Set());
    if (!target) return;
    void getOfflineDeck(target.id).then((deck) => {
      const words = deck?.entries.flatMap((entry) => entry.vocab) ?? [];
      if (!cancelled) setKnown(new Set(words.map((one) => `${one.surface}/${one.reading}`)));
    });
    return () => {
      cancelled = true;
    };
  }, [target?.id, version]);

  const added = theirs ?? { surface, reading: containsKanji(surface) ? normaliseReading(reading) : surface };
  const alreadyThere = surface !== '' && known.has(`${added.surface}/${added.reading}`);

  // --- the text ---------------------------------------------------------
  const chooseWord = (value: string) => {
    setWord(value);
    setSuggest(false);
    setTypedReading(null);
    setPicked(undefined);
    setNotice(null);
  };

  const take = async (text: string) => {
    const clean = cleanText(text);
    setError(null);
    if (!clean) {
      setError(t('addWord.nothingToPaste'));
      return;
    }
    setMeaning('');
    if (!isPassage(text)) {
      setPassage(null);
      chooseWord(clean);
      return;
    }
    chooseWord('');
    setPassage({ text: clean, words: null });
    const offline = async () => analyzeOffline(clean, await offlineDecks(), meaningLanguage);
    const result = await (isOnline ? analyzeText(clean, undefined, meaningLanguage).catch(offline) : offline());
    setPassage({ text: clean, words: wordsOf(result) });
  };

  // What another app sent, now or while this page is open.
  const latestTake = useRef(take);
  latestTake.current = take;
  useEffect(() => takeTexts((text) => void latestTake.current(text)), []);

  const paste = async () => {
    try {
      await take(await Clipboard.getStringAsync());
    } catch {
      // The browser or the learner did not allow it; typing still works.
      setError(t('addWord.nothingToPaste'));
    }
  };

  // --- adding -----------------------------------------------------------
  const sent = meaningToSend(meaning, meaningLanguage, theirs);
  const suggestible = pairings.can_propose && surface !== '' && match === null && lookup.status !== 'loading';
  const problem = theirs ? null : wordProblem(surface, reading, meaning);
  const ready =
    problem === null && sent !== null && surface !== '' && !alreadyThere && (target !== null || (chosen === NEW_DECK && title.trim() !== ''));

  const add = async () => {
    if (!sent) return;
    const deck = target ?? { id: newId(), title: title.trim(), isNew: true };
    setAdding(true);
    setError(null);
    try {
      await addWord({
        deck,
        tango: theirs ? theirs.tango : tangoOf(surface, reading),
        meaning: sent.text,
        language: sent.language,
        kanjibase: match ? { id: match.kb_entity_id, choice } : null,
        propose: suggestible && suggest,
      });
      remember({ deck_id: deck.id, kb_choice: match ? choice : remembered?.kb_choice ?? null });
      setDeckId(deck.id);
      setNewTitle(null);
      chooseWord('');
      setMeaning('');
      setKbChoice(null);
      setNotice(t('addWord.added', { word: added.surface, deck: deck.title }));
      // The whole sync, not only handing it in: the deck here has to get the word too.
      if (autoAllowed) void syncNow();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setAdding(false);
    }
  };

  return (
    <Screen>
      <PageHeader
        title={t('addWord.title')}
        subtitle={t('addWord.subtitle')}
        action={<Button label={t('addWord.paste')} variant="secondary" onPress={() => void paste()} />}
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {passage ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.passage, { color: palette.text }]}>{passage.text}</Text>
            {passage.words === null ? <ActivityIndicator color={palette.primary} /> : null}
            {passage.words?.length === 0 ? <Hint>{t('addWord.noWords')}</Hint> : null}
            {passage.words?.length ? (
              <>
                <Hint>{t('addWord.pickWord')}</Hint>
                <View style={styles.chips}>
                  {passage.words.map((one) => (
                    <Pressable
                      key={one}
                      accessibilityRole="button"
                      aria-selected={one === surface}
                      onPress={() => chooseWord(one)}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: one === surface ? palette.primarySoft : palette.surfaceAlt,
                          borderColor: one === surface ? palette.primary : palette.border,
                        },
                      ]}
                    >
                      <Text style={[styles.chipText, { color: palette.text }]}>{one}</Text>
                    </Pressable>
                  ))}
                </View>
              </>
            ) : null}
          </View>
        </Card>
      ) : null}

      <Card>
        <View style={styles.block}>
          <TextField
            label={t('addWord.word')}
            value={word}
            onChangeText={chooseWord}
            autoCapitalize="none"
            autoCorrect={false}
            maxLength={64}
          />
          {surface ? (
            <KanjiBaseWords
              lookup={lookup}
              match={match}
              onPick={(found) => {
                setPicked(found);
                setTypedReading(null);
              }}
              choice={choice}
              onChoose={setKbChoice}
            />
          ) : null}
          {!theirs && containsKanji(surface) ? (
            <View style={styles.field}>
              <TextField
                label={t('addWord.reading')}
                value={reading}
                onChangeText={(value) => setTypedReading(romajiToKana(value))}
                onBlur={() => typedReading && setTypedReading(romajiToKana(typedReading, { final: true }))}
                autoCapitalize="none"
                autoCorrect={false}
                maxLength={128}
              />
              <Hint>{t('addWord.readingHint')}</Hint>
            </View>
          ) : null}
          {theirs?.meanings[meaningLanguage] ? null : (
            <TextField
              label={t('addWord.meaning', { language: languageName(meaningLanguage, t) })}
              value={meaning}
              onChangeText={setMeaning}
              maxLength={500}
            />
          )}
          {suggestible ? (
            <Pressable
              accessibilityRole="checkbox"
              aria-checked={suggest}
              accessibilityLabel={t('addWord.suggest')}
              onPress={() => setSuggest((on) => !on)}
              style={styles.suggest}
            >
              <Checkbox state={suggest ? 'checked' : 'unchecked'} />
              <View style={styles.suggestText}>
                <Text style={[styles.waiting, { color: palette.text }]}>{t('addWord.suggest')}</Text>
                <Hint>{t('addWord.suggestHint')}</Hint>
              </View>
            </Pressable>
          ) : null}
        </View>
      </Card>

      <Card>
        <View style={styles.block}>
          <SearchSelect
            label={t('addWord.deck')}
            multiple={false}
            options={[
              ...targets.map((deck) => ({ value: deck.id, label: deck.title })),
              { value: NEW_DECK, label: t('addWord.newDeck') },
            ]}
            selected={chosen ? [chosen] : []}
            onChange={([value]) => setDeckId(value)}
            placeholder={t('addWord.chooseDeck')}
            searchPlaceholder={t('addWord.searchDecks')}
            noMatches={t('addWord.noDeckMatches')}
          />
          {chosen === NEW_DECK ? (
            <TextField label={t('addWord.newDeckTitle')} value={title} onChangeText={setNewTitle} maxLength={64} />
          ) : null}
          <Hint>{t('addWord.deckHint')}</Hint>
          {alreadyThere ? <Banner>{t('addWord.alreadyThere', { word: added.surface })}</Banner> : null}
          <Button label={t('addWord.add')} onPress={() => void add()} disabled={!ready} loading={adding} />
        </View>
      </Card>

      <WordPairings words={pairings.words} showWaiting refresh={pairings.refresh} />

      {queue.length > 0 ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.heading, { color: palette.text }]}>{t('addWord.waiting')}</Text>
            <Hint>{t('addWord.waitingHint')}</Hint>
            {queue.map((op) => (
              <Text key={op.op_id} style={[styles.waiting, { color: palette.text }]}>
                {`${surfaceOfTango(String(op.tango))} · ${String(op.meaning)}`}
              </Text>
            ))}
          </View>
        </Card>
      ) : null}
    </Screen>
  );
}

function Hint({ children }: { children: React.ReactNode }) {
  const { palette } = useTheme();
  return <Text style={[styles.hint, { color: palette.textMuted }]}>{children}</Text>;
}

const styles = StyleSheet.create({
  block: { gap: spacing.lg },
  field: { gap: spacing.xs },
  suggest: { flexDirection: 'row', gap: spacing.md },
  suggestText: { flex: 1, gap: spacing.xs },
  passage: { fontSize: 18, lineHeight: 28 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  chipText: { fontSize: 17 },
  heading: { fontSize: 16, fontWeight: '700' },
  hint: { fontSize: 13, lineHeight: 19 },
  waiting: { fontSize: 15, lineHeight: 22 },
});
