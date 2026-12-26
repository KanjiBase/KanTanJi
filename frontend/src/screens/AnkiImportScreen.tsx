import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { importAnki, previewAnki } from '../api/anki';
import { ApiError } from '../api/client';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import { FoundWordRow } from '../components/KanjiBaseWords';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useSync } from '../context/SyncContext';
import { useLearning } from '../hooks/useLearning';
import { useMeaningLanguages } from '../hooks/useMeaningLanguages';
import { useMyDecks } from '../hooks/useMyDecks';
import { useI18n, type TranslationKey } from '../i18n';
import {
  actionFor,
  canBeDeck,
  choicesOf,
  makesDeck,
  unitsToLearn,
  NOTHING_DECIDED,
  titleFor,
  toDecide,
  typesInUse,
  type AnkiAction,
  type AnkiCounts,
  type AnkiDecisions,
  type AnkiDeck,
  type AnkiFields,
  type AnkiPreview,
  type AnkiResult,
} from '../lib/ankiImport';
import { languageName } from '../lib/languages';
import { pickAnyFile, type ChosenFile } from '../lib/filePicker';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';

const ACTIONS: { value: AnkiAction; labelKey: TranslationKey }[] = [
  { value: 'kanjibase', labelKey: 'anki.kanjibase' },
  { value: 'progress', labelKey: 'anki.progress' },
  { value: 'deck', labelKey: 'anki.deck' },
  { value: 'skip', labelKey: 'anki.skip' },
];
const COUNTS: [keyof AnkiCounts, TranslationKey][] = [
  ['recognised', 'anki.recognised'],
  ['unsure', 'anki.unsure'],
  ['own', 'anki.own'],
  ['incomplete', 'anki.incomplete'],
  ['phrases', 'anki.phrases'],
  ['blank', 'anki.blank'],
  ['other', 'anki.other'],
];
const ROLES: [keyof AnkiFields, TranslationKey][] = [
  ['word', 'anki.fieldWord'],
  ['reading', 'anki.fieldReading'],
  ['meaning', 'anki.fieldMeaning'],
];
/** What a field that a note type does not have is chosen as. */
const NONE = '';

/**
 * Bringing decks and progress over from Anki. The server reads the export and
 * says what it recognised; the learner decides what to take of each deck.
 */
export default function AnkiImportScreen() {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { navigate } = useNavigation();
  const { syncNow } = useSync();
  const { setActive } = useLearning();
  const { details } = useMyDecks();
  const [files, setFiles] = useState<ChosenFile[]>([]);
  const [preview, setPreview] = useState<AnkiPreview | null>(null);
  const [decided, setDecided] = useState<AnkiDecisions>(NOTHING_DECIDED);
  const [busy, setBusy] = useState<'reading' | 'importing' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<AnkiResult | null>(null);
  const [showFields, setShowFields] = useState(false);
  useUnsavedChanges(files.length > 0 && done === null && busy !== 'importing');

  const failed = (err: unknown) => setError(err instanceof ApiError ? err.message : t('import.readFailed'));

  // Read again when a file is added or a field is something else: that changes what is recognised.
  const fields = JSON.stringify(decided.fields);
  useEffect(() => {
    if (files.length === 0) return;
    const controller = new AbortController();
    setBusy('reading');
    setError(null);
    previewAnki(files, choicesOf(null, { ...NOTHING_DECIDED, fields: JSON.parse(fields) }, meaningLanguage), controller.signal)
      .then((found) => {
        if (controller.signal.aborted) return;
        setPreview(found);
        setBusy(null);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        failed(err);
        setBusy(null);
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [files, fields, meaningLanguage]);

  const choose = async () => {
    try {
      const file = await pickAnyFile('.apkg,.colpkg');
      if (file) setFiles((current) => [...current, file]);
    } catch (err) {
      failed(err);
    }
  };
  const startOver = () => {
    setFiles([]);
    setPreview(null);
    setDecided(NOTHING_DECIDED);
    setDone(null);
    setError(null);
  };
  const submit = async () => {
    setBusy('importing');
    setError(null);
    try {
      setDone(await importAnki(files, choicesOf(preview, decided, meaningLanguage)));
      const units = preview ? unitsToLearn(preview, decided) : [];
      if (units.length) setActive([...details.values()], units, true);
      // The new decks and what is known by now have to get to this device.
      void syncNow();
    } catch (err) {
      failed(err);
    } finally {
      setBusy(null);
    }
  };

  if (done) {
    return (
      <Screen>
        <PageHeader title={t('anki.title')} />
        <Card>
          <View style={styles.block}>
            <Banner tone="success">{t('anki.done', { reviews: done.reviews, items: done.items })}</Banner>
            {done.decks.length > 0 ? <Hint>{t('anki.madeDecks', { decks: done.decks.join(', ') })}</Hint> : null}
            <Hint>{t('anki.again')}</Hint>
            <View style={styles.row}>
              <Button label={t('myDecks.all')} onPress={() => navigate('myDecks')} />
              <Button variant="secondary" label={t('anki.another')} onPress={startOver} />
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  const unsure = preview ? toDecide(preview, decided) : [];
  const types = preview ? typesInUse(preview, decided) : [];
  const taken = preview?.decks.some((deck) => actionFor(deck, decided) !== 'skip') ?? false;

  return (
    <Screen>
      <PageHeader title={t('anki.title')} subtitle={t('anki.subtitle')} />
      {error ? <Banner tone="error">{error}</Banner> : null}

      <Card>
        <View style={styles.block}>
          <Heading>{t('anki.theFile')}</Heading>
          <Hint>{t('anki.howPhone')}</Hint>
          <Hint>{t('anki.howComputer')}</Hint>
          {files.map((file, index) => (
            <Text key={index} style={[styles.file, { color: palette.text }]}>
              {file.name}
            </Text>
          ))}
          <View style={styles.row}>
            <Button
              label={t(files.length ? 'anki.addFile' : 'anki.pickFile')}
              variant={files.length ? 'secondary' : 'primary'}
              disabled={busy !== null}
              onPress={() => void choose()}
            />
            {files.length ? <Button variant="ghost" label={t('anki.startOver')} disabled={busy !== null} onPress={startOver} /> : null}
          </View>
          {files.length ? <Hint>{t('anki.addFileHint')}</Hint> : null}
        </View>
      </Card>

      {busy === 'reading' ? (
        <View style={styles.row}>
          <ActivityIndicator color={palette.primary} />
          <Hint>{t('anki.reading')}</Hint>
        </View>
      ) : null}

      {preview ? (
        <>
          {preview.has_reviews ? null : <Banner>{t('anki.noReviews')}</Banner>}
          <Heading>{t('anki.decks')}</Heading>
          <Hint>{t('anki.decksHint')}</Hint>
          {preview.decks.map((deck) => (
            <DeckCard
              key={deck.name}
              deck={deck}
              action={actionFor(deck, decided)}
              title={titleFor(deck, decided)}
              onAction={(action) => setDecided({ ...decided, actions: { ...decided.actions, [deck.name]: action } })}
              language={decided.languages[deck.name] ?? meaningLanguage}
              onLanguage={(language) => setDecided({ ...decided, languages: { ...decided.languages, [deck.name]: language } })}
              onTitle={(title) => setDecided({ ...decided, titles: { ...decided.titles, [deck.name]: title } })}
            />
          ))}

          {unsure.length > 0 ? (
            <>
              <Heading>{t('anki.whichWord')}</Heading>
              <Hint>{t('anki.whichWordHint')}</Hint>
              {unsure.map((word) => {
                const pick = (id: string | null) => setDecided({ ...decided, words: { ...decided.words, [word.note]: id } });
                return (
                  <Card key={word.note}>
                    <View style={styles.block} testID={`unsure-${word.surface}`}>
                      <Text style={[styles.file, { color: palette.text }]}>
                        {[word.surface, word.reading, word.meaning].filter(Boolean).join(' · ')}
                      </Text>
                      {word.candidates.map((one) => (
                        <FoundWordRow
                          key={one.kb_entity_id}
                          word={one}
                          selected={decided.words[word.note] === one.kb_entity_id}
                          onPress={() => pick(one.kb_entity_id)}
                        />
                      ))}
                      <OptionRow
                        size="sm"
                        choices={[{ value: 'none', label: t('addWord.noneOfThese') }]}
                        selected={decided.words[word.note] === null ? 'none' : ''}
                        onSelect={() => pick(null)}
                      />
                    </View>
                  </Card>
                );
              })}
            </>
          ) : null}

          {types.length > 0 ? (
            <Card>
              <View style={styles.block}>
                <View style={styles.row}>
                  <Heading>{t('anki.fields')}</Heading>
                  <Button
                    size="sm"
                    variant="ghost"
                    label={t(showFields ? 'anki.hideFields' : 'anki.showFields')}
                    onPress={() => setShowFields((shown) => !shown)}
                  />
                </View>
                <Hint>{t('anki.fieldsHint')}</Hint>
                {showFields
                  ? types.map((type) => (
                      <View key={type.id} style={styles.block}>
                        <Text style={[styles.file, { color: palette.text }]}>{type.name}</Text>
                        {ROLES.map(([role, labelKey]) => (
                          <View key={role} style={styles.role}>
                            <Hint>{t(labelKey)}</Hint>
                            <OptionRow
                              size="sm"
                              choices={[
                                ...Object.entries(type.fields).map(([name, sample]) => ({
                                  value: name,
                                  label: sample ? `${name}: ${sample.slice(0, 24)}` : name,
                                })),
                                { value: NONE, label: t('anki.noField') },
                              ]}
                              selected={type.chosen[role] ?? NONE}
                              onSelect={(name) =>
                                setDecided({
                                  ...decided,
                                  fields: { ...decided.fields, [type.id]: { ...type.chosen, [role]: name || null } },
                                })
                              }
                            />
                          </View>
                        ))}
                      </View>
                    ))
                  : null}
              </View>
            </Card>
          ) : null}

          <Card>
            <View style={styles.block}>
              <Hint>{t('anki.whatCounts')}</Hint>
              <View style={styles.row}>
                <Button
                  label={t(busy === 'importing' ? 'anki.importing' : 'anki.import')}
                  loading={busy === 'importing'}
                  disabled={!taken || busy !== null}
                  onPress={() => void submit()}
                />
              </View>
            </View>
          </Card>
        </>
      ) : null}
    </Screen>
  );
}

type DeckCardProps = {
  deck: AnkiDeck;
  action: AnkiAction;
  title: string;
  onAction: (action: AnkiAction) => void;
  onTitle: (title: string) => void;
  language: string;
  onLanguage: (language: string) => void;
};

function DeckCard({ deck, action, title, onAction, onTitle, language, onLanguage }: DeckCardProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const languages = [...new Set([...useMeaningLanguages(), language])];
  const counts = COUNTS.filter(([name]) => deck.counts[name] > 0).map(([name, key]) => t(key, { count: deck.counts[name] }));
  return (
    <Card>
      <View style={styles.block} testID={`anki-${deck.name}`}>
        <Text style={[styles.deck, { color: palette.text }]}>{deck.name.replaceAll('::', ' › ')}</Text>
        <Hint>{t('anki.deckSize', { notes: deck.notes, reviews: deck.all_reviews })}</Hint>
        <Hint>{counts.join(' · ')}</Hint>
        <OptionRow<AnkiAction>
          size="sm"
          choices={ACTIONS.filter(({ value }) => value === 'skip' || (canBeDeck(deck) && (value !== 'kanjibase' || deck.kanjibase.length > 0))).map(({ value, labelKey }) => ({
            value,
            label: t(labelKey),
          }))}
          selected={action}
          onSelect={onAction}
        />
        {action === 'kanjibase' ? <Hint>{t(deck.extra ? 'anki.kanjibaseExtra' : 'anki.kanjibaseHint', { count: deck.extra })}</Hint> : null}
        {makesDeck(deck, action) ? (
          <>
            <TextField label={t('import.deckName')} value={title} onChangeText={onTitle} maxLength={64} />
            <View style={styles.role}>
              <Hint>{t('anki.language')}</Hint>
              <OptionRow
                size="sm"
                choices={languages.map((code) => ({ value: code, label: languageName(code, t) }))}
                selected={language}
                onSelect={onLanguage}
              />
            </View>
          </>
        ) : null}
      </View>
    </Card>
  );
}

function Heading({ children }: { children: string }) {
  const { palette } = useTheme();
  return <Text style={[styles.heading, { color: palette.text }]}>{children}</Text>;
}

function Hint({ children }: { children: string }) {
  const { palette } = useTheme();
  return <Text style={[styles.hint, { color: palette.textMuted }]}>{children}</Text>;
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  role: { gap: spacing.xs },
  heading: { fontSize: 20, fontWeight: '700' },
  deck: { fontSize: 17, fontWeight: '700' },
  file: { fontSize: 15, fontWeight: '600' },
  hint: { fontSize: 14, lineHeight: 21, flexShrink: 1 },
});
