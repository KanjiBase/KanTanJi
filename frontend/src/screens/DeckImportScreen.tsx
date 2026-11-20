import React, { useEffect, useMemo, useState } from 'react';
import { Platform, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { importDeck, previewImport, type ImportPreview, type ImportedDeck } from '../api/decks';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ImportEditor from '../components/ImportEditor';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { canPickFiles, pickTextFile } from '../lib/filePicker';
import {
  deckDraftFrom,
  draftTotals,
  draftsToChoices,
  draftsToDocument,
  lessonsToInput,
  type DeckDraft,
} from '../lib/importDraft';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';

/** Where an import lands. Only an administrator ever sees the choice. */
type Destination = 'mine' | 'library';

/**
 * Turns a name into something the slug pattern accepts (`[A-Za-z0-9._-]+`).
 *
 * Accents are folded rather than dropped, so "Příklad" becomes "Priklad" instead
 * of "Pr-klad". A title written entirely in Japanese reduces to nothing, which
 * is what the caller's fallback is for.
 */
function slugify(value: string): string {
  return value
    .normalize('NFKD')
    // Drop the combining marks NFKD just split off, so they do not become "-".
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^A-Za-z0-9._-]+/g, '-')
    .replace(/^[-.]+|[-.]+$/g, '')
    .slice(0, 128);
}

type Preview =
  | { ok: true; entries: unknown[]; kanji: number; words: number }
  | { ok: false; message: string };

/**
 * JSON or a CSV sheet, told apart by content: a deck document is an array (or,
 * mistakenly, an object), while a sheet row starts with a key such as `kanji`.
 */
function formatOf(text: string): 'json' | 'csv' | null {
  const start = text.trimStart();
  if (!start) return null;
  return start.startsWith('[') || start.startsWith('{') ? 'json' : 'csv';
}

/**
 * What the server made of a pasted or chosen file: for a sheet, the deck it
 * reads out of it; for either format, the kanji KanjiBase also has.
 */
type SheetState =
  | { status: 'idle' }
  | { status: 'reading' }
  | { status: 'read'; text: string; result: ImportPreview }
  | { status: 'failed'; message: string };

/** How long typing must pause before a file is sent to be read. */
const SHEET_DELAY_MS = 400;

const FILE_EXTENSION = /\.(json|csv|tsv|txt)$/i;

export default function DeckImportScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const [raw, setRaw] = useState('');
  const [fileName, setFileName] = useState<string | null>(null);
  const [title, setTitle] = useState('');
  const [slugInput, setSlugInput] = useState('');
  const [destination, setDestination] = useState<Destination>('mine');

  const [reading, setReading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<ImportedDeck | null>(null);
  const [sheet, setSheet] = useState<SheetState>({ status: 'idle' });
  //-- The file as the learner is editing it, once the server has read it.
  const [drafts, setDrafts] = useState<DeckDraft | null>(null);
  // Something read in or being reviewed, and not imported yet.
  useUnsavedChanges(!done && !importing && (drafts !== null || raw.trim().length > 0));

  const format = formatOf(raw);

  /**
   * A cheap local sanity check and a word count, so a mistyped file is obvious
   * before a round trip. The authoritative validation stays on the server —
   * duplicating `parse_deck_document` here would be a second set of rules to
   * keep in step for no real gain.
   */
  const preview = useMemo<Preview | null>(() => {
    const text = raw.trim();
    if (!text || format !== 'json') return null;

    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch (err) {
      return { ok: false, message: t('import.invalidJson', { reason: (err as Error).message }) };
    }
    if (!Array.isArray(parsed)) return { ok: false, message: t('import.notArray') };

    const rows = parsed as Record<string, unknown>[];
    const kanji = rows.filter(
      (row) => row && typeof row === 'object' && typeof row.kanji === 'string' && row.kanji.trim(),
    ).length;
    const words = rows.reduce(
      (total, row) => total + (Array.isArray(row?.vocab) ? row.vocab.length : 0),
      0,
    );
    return { ok: true, entries: parsed, kanji, words };
  }, [raw, format, t]);

  // The file goes to the server: a sheet is read there, with the same
  // conventions KanjiBase uses for the original spreadsheets, and either
  // format's kanji are compared with the library (KanjiBase's) — so the
  // learner can choose what to take from it before importing.
  const jsonEntries = format === 'json' && preview?.ok ? preview.entries : null;
  useEffect(() => {
    setDrafts(null);
    if (format !== 'csv' && jsonEntries === null) {
      setSheet({ status: 'idle' });
      return;
    }
    const controller = new AbortController();
    setSheet({ status: 'reading' });
    const timer = setTimeout(() => {
      previewImport(
        format === 'csv' ? { format: 'csv', text: raw } : { format: 'json', entries: jsonEntries ?? [] },
        controller.signal,
      )
        .then((result) => {
          if (controller.signal.aborted) return;
          setSheet({ status: 'read', text: raw, result });
          setDrafts(deckDraftFrom(result.document ?? [], result.matches, result.lessons ?? [], result.language ?? 'cs'));
        })
        .catch((err) => {
          if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
          setSheet({
            status: 'failed',
            message: err instanceof ApiError ? err.message : t('import.failed'),
          });
        });
    }, SHEET_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [raw, format, jsonEntries, t]);

  // Edits apply to the server's reading of the file, so they count only while
  // that reading is of the text in the box.
  const editing = sheet.status === 'read' && sheet.text === raw && drafts !== null ? drafts : null;
  const totals = editing ? draftTotals(editing.drafts) : null;

  /** The deck document to import, once there is a usable one: as edited, if it could be. */
  const entries: unknown[] | null = editing
    ? totals && totals.words > 0
      ? draftsToDocument(editing.drafts, sheet.status === 'read' ? sheet.result.language ?? 'cs' : 'cs')
      : null
    : format === 'json'
      ? preview?.ok
        ? preview.entries
        : null
      : sheet.status === 'read' && sheet.text === raw && sheet.result.word_count > 0
        ? sheet.result.entries
        : null;

  const slug = useMemo(() => {
    const chosen = slugify(slugInput);
    if (chosen) return chosen;
    const fromTitle = slugify(title);
    if (fromTitle) return fromTitle;
    const fromFile = slugify((fileName ?? '').replace(FILE_EXTENSION, ''));
    return fromFile || 'imported-deck';
  }, [slugInput, title, fileName]);

  const choose = async () => {
    setReading(true);
    setError(null);
    try {
      const picked = await pickTextFile(
        '.json,.csv,.tsv,.txt,application/json,text/csv,text/tab-separated-values,text/plain',
      );
      if (!picked) return;
      setRaw(picked.text);
      setFileName(picked.name);
      // The file name is the best guess at a deck name, and most people keep it.
      if (!title.trim()) setTitle(picked.name.replace(FILE_EXTENSION, '').replace(/[_-]+/g, ' '));
    } catch {
      setError(t('import.readFailed'));
    } finally {
      setReading(false);
    }
  };

  const submit = async () => {
    setError(null);
    if (format === null) {
      setError(t('import.needJson'));
      return;
    }
    if (preview && !preview.ok) {
      setError(preview.message);
      return;
    }
    if (entries === null) {
      setError(sheet.status === 'failed' ? sheet.message : t('import.csvNothing'));
      return;
    }
    if (!title.trim()) {
      setError(t('import.needName'));
      return;
    }

    setImporting(true);
    try {
      const result = await importDeck({
        slug,
        title: title.trim(),
        entries,
        asLibrary: destination === 'library',
        kanjibase:
          editing && sheet.status === 'read'
            ? draftsToChoices(editing.drafts, [...sheet.result.matches, ...editing.found])
            : [],
        // The edited document names its lessons by key; a file sent as it is names them itself.
        lessons: editing ? lessonsToInput(editing.lessons) : undefined,
      });
      setDone(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('import.failed'));
    } finally {
      setImporting(false);
    }
  };

  const reset = () => {
    setRaw('');
    setFileName(null);
    setTitle('');
    setSlugInput('');
    setDone(null);
    setError(null);
    setSheet({ status: 'idle' });
    setDrafts(null);
  };

  if (done) {
    return (
      <Screen>
        <View style={styles.titleBlock}>
          <Text style={[styles.pageTitle, { color: palette.text }]}>{t('import.title')}</Text>
        </View>
        <Card>
          <View style={styles.block}>
            <Banner tone="success">
              {t('import.done', {
                title: done.deck.title,
                kanji: done.imported_kanji,
                words: done.imported_vocab,
              })}
            </Banner>
            {destination === 'library' ? (
              <Banner>{t('import.wentToLibrary')}</Banner>
            ) : null}
            <View style={styles.actions}>
              <Button label={t('import.practiseIt')} onPress={() => navigate('decks')} />
              <Button label={t('import.another')} variant="secondary" onPress={reset} />
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('import.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.subtitle')}</Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}

      <Card>
        <View style={styles.block}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('import.theFile')}
          </Text>

          {canPickFiles ? (
            <View style={styles.actions}>
              <Button
                label={reading ? t('import.reading') : t('import.pickFile')}
                loading={reading}
                onPress={choose}
              />
              {fileName ? (
                <Text style={[styles.fileName, { color: palette.textMuted }]} numberOfLines={1}>
                  {fileName}
                </Text>
              ) : null}
            </View>
          ) : (
            <Banner>{t('import.noPickerHere')}</Banner>
          )}

          <TextField
            label={t('import.orPaste')}
            value={raw}
            onChangeText={setRaw}
            placeholder={t('import.pastePlaceholder')}
            multiline
            numberOfLines={8}
            autoCapitalize="none"
            autoCorrect={false}
            spellCheck={false}
            style={[styles.code, { minHeight: isWide ? 180 : 140 }]}
          />

          {format === 'csv' ? (
            <SheetPreview sheet={sheet} />
          ) : preview === null ? (
            <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.formatHint')}</Text>
          ) : preview.ok ? (
            <Banner tone="success">
              {t('import.preview', { kanji: preview.kanji, words: preview.words })}
            </Banner>
          ) : (
            <Banner tone="error">{preview.message}</Banner>
          )}
        </View>
      </Card>

      {editing && editing.drafts.length > 0 && sheet.status === 'read' ? (
        <Card>
          <View style={styles.block}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('import.edit.title')}</Text>
            <ImportEditor
              value={editing}
              matches={sheet.result.matches}
              language={sheet.result.language ?? 'cs'}
              onChange={setDrafts}
            />
          </View>
        </Card>
      ) : null}

      <Card>
        <View style={styles.block}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('import.theDeck')}
          </Text>

          <TextField
            label={t('import.deckName')}
            value={title}
            onChangeText={setTitle}
            placeholder={t('import.deckNamePlaceholder')}
          />

          {/* Publishing to the shared library is an admin capability; the server
              refuses the flag from anybody else, so hiding it is only tidiness. */}
          {isAdmin ? (
            <>
              <Text style={[styles.subheading, { color: palette.textMuted }]}>
                {t('import.destination')}
              </Text>
              <OptionRow<Destination>
                selected={destination}
                onSelect={setDestination}
                choices={[
                  { value: 'mine', label: t('import.destinationMine') },
                  { value: 'library', label: t('import.destinationLibrary') },
                ]}
              />
              {destination === 'library' ? (
                <>
                  <TextField
                    label={t('import.slug')}
                    value={slugInput}
                    onChangeText={setSlugInput}
                    placeholder={slug}
                    autoCapitalize="none"
                    autoCorrect={false}
                  />
                  <Banner tone="info">{t('import.libraryHint', { slug })}</Banner>
                </>
              ) : null}
            </>
          ) : null}

          {totals ? (
            <Text style={[styles.muted, { color: totals.words ? palette.textMuted : palette.danger }]}>
              {totals.words
                ? t('import.edit.willImport', { kanji: totals.kanji, words: totals.words })
                : t('import.edit.nothingToImport')}
            </Text>
          ) : null}

          <Button
            label={importing ? t('import.importing') : t('import.submit')}
            loading={importing}
            disabled={entries === null}
            onPress={submit}
            fullWidth={!isWide}
          />
        </View>
      </Card>
    </Screen>
  );
}

/** What was read from a sheet: the counts, then any rows that had problems. */
function SheetPreview({ sheet }: { sheet: SheetState }) {
  const { palette } = useTheme();
  const { t } = useI18n();

  if (sheet.status === 'idle' || sheet.status === 'reading') {
    return <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.csvReading')}</Text>;
  }
  if (sheet.status === 'failed') return <Banner tone="error">{sheet.message}</Banner>;

  const { result } = sheet;
  const hidden = result.issue_count - result.issues.length;
  return (
    <View style={styles.sheet}>
      {result.word_count > 0 ? (
        <Banner tone="success">
          {t('import.csvPreview', { kanji: result.kanji_count, words: result.word_count })}
        </Banner>
      ) : (
        <Banner tone="error">{t('import.csvNothing')}</Banner>
      )}
      {result.issues.map((issue, index) => (
        <Text
          key={index}
          style={[
            styles.issue,
            { color: issue.severity === 'error' ? palette.danger : palette.textMuted },
          ]}
        >
          {issue.row > 0 ? t('import.csvRow', { row: issue.row, message: issue.message }) : issue.message}
        </Text>
      ))}
      {hidden > 0 ? (
        <Text style={[styles.issue, { color: palette.textMuted }]}>
          {t('import.csvMore', { count: hidden })}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  sheet: { gap: spacing.sm },
  issue: { fontSize: 13, lineHeight: 19 },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  subheading: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  muted: { fontSize: 15, lineHeight: 22 },
  block: { gap: spacing.lg },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
  },
  fileName: { fontSize: 14, flexShrink: 1 },
  code: {
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
    fontSize: 13,
    textAlignVertical: 'top',
  },
});
