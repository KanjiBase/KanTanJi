import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import type { KanjiMatch } from '../api/decks';
import { useI18n } from '../i18n';
import {
  differs,
  joinReadings,
  newWord,
  type Draft,
  type DraftWord,
} from '../lib/importDraft';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import Checkbox from './Checkbox';
import OptionRow from './OptionRow';
import { Badge, Tag } from './TaskCard';
import TextField from './TextField';

/** Kanji shown per page: a long file can have hundreds. */
const PAGE = 20;
/** KanjiBase words listed before "show all". */
const WORDS_SHOWN = 6;

type Filter = 'all' | 'kanjibase' | 'differs' | 'notInKanjiBase' | 'kana';

type Props = {
  drafts: Draft[];
  matches: KanjiMatch[];
  /** The library's primary language: the one the kanji meaning is edited in. */
  language: string;
  onChange: (drafts: Draft[]) => void;
};

/**
 * The deck about to be imported, every kanji editable in place.
 *
 * For a kanji KanjiBase (the library) also has, its data stands next to the
 * file's: readings and meaning can follow KanjiBase's — kept up to date with
 * it — or be the learner's own, typed into the fields (KanjiBase's can be
 * copied in to start from). KanjiBase's words the file lacks can be ticked in.
 * Every kanji's words can be corrected, added or removed, and a kanji can be
 * left out of the import altogether.
 */
export default function ImportEditor({ drafts, matches, language, onChange }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [filter, setFilter] = useState<Filter>('all');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);

  const byKanji = useMemo(() => new Map(matches.map((match) => [match.kanji, match])), [matches]);
  const counts = useMemo(() => {
    const kanji = drafts.filter((draft) => draft.kanji);
    return {
      all: drafts.length,
      kanjibase: kanji.filter((draft) => byKanji.has(draft.kanji)).length,
      differs: kanji.filter((draft) => differs(byKanji.get(draft.kanji))).length,
      notInKanjiBase: kanji.filter((draft) => !byKanji.has(draft.kanji)).length,
      kana: drafts.filter((draft) => !draft.kanji).length,
    };
  }, [drafts, byKanji]);

  const query = search.trim();
  const shown = drafts.filter((draft) => {
    const match = byKanji.get(draft.kanji);
    const passes =
      filter === 'all' ||
      (filter === 'kanjibase' && Boolean(match)) ||
      (filter === 'differs' && differs(match)) ||
      (filter === 'notInKanjiBase' && Boolean(draft.kanji) && !match) ||
      (filter === 'kana' && !draft.kanji);
    if (!passes) return false;
    if (!query) return true;
    return (
      draft.kanji.includes(query) ||
      draft.imi.includes(query) ||
      draft.words.some((word) => word.tango.includes(query) || word.imi.includes(query))
    );
  });
  const pages = Math.max(1, Math.ceil(shown.length / PAGE));
  const current = Math.min(page, pages - 1);
  const visible = shown.slice(current * PAGE, current * PAGE + PAGE);

  const update = (id: string, change: (draft: Draft) => Draft) =>
    onChange(drafts.map((draft) => (draft.id === id ? change(draft) : draft)));

  const everywhere = (mode: 'kanjibase' | 'mine' | 'words' | 'noWords') =>
    onChange(
      drafts.map((draft) => {
        const match = byKanji.get(draft.kanji);
        if (!match) return draft;
        if (mode === 'kanjibase') return { ...draft, kbReadings: true, kbMeaning: true };
        if (mode === 'mine') return { ...draft, kbReadings: false, kbMeaning: false };
        if (mode === 'words') return { ...draft, kbWords: match.extra_words.map((word) => word.kb_entity_id) };
        return { ...draft, kbWords: [] };
      }),
    );

  const choices: { value: Filter; label: string }[] = [
    { value: 'all', label: t('import.edit.filterAll', { count: counts.all }) },
    { value: 'kanjibase', label: t('import.edit.filterKanjiBase', { count: counts.kanjibase }) },
    { value: 'differs', label: t('import.edit.filterDiffers', { count: counts.differs }) },
    { value: 'notInKanjiBase', label: t('import.edit.filterNotInKanjiBase', { count: counts.notInKanjiBase }) },
    ...(counts.kana ? [{ value: 'kana' as Filter, label: t('import.edit.filterKana', { count: counts.kana }) }] : []),
  ];

  return (
    <View style={styles.wrapper}>
      <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.edit.explain')}</Text>

      <View style={styles.toolbar}>
        <OptionRow<Filter>
          size="sm"
          selected={filter}
          onSelect={(value) => {
            setFilter(value);
            setPage(0);
          }}
          choices={choices}
        />
        <View style={styles.search}>
          <TextField
            value={search}
            onChangeText={(value) => {
              setSearch(value);
              setPage(0);
            }}
            placeholder={t('import.edit.search')}
            accessibilityLabel={t('import.edit.search')}
            style={styles.compact}
          />
        </View>
      </View>

      {counts.kanjibase ? (
        <View style={styles.bulk}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('import.edit.everyKanji')}</Text>
          <Button size="sm" variant="secondary" label={t('import.edit.useKanjiBaseAll')} onPress={() => everywhere('kanjibase')} />
          <Button size="sm" variant="secondary" label={t('import.edit.keepMineAll')} onPress={() => everywhere('mine')} />
          <Button size="sm" variant="secondary" label={t('import.edit.addWordsAll')} onPress={() => everywhere('words')} />
          <Button size="sm" variant="secondary" label={t('import.edit.noWordsAll')} onPress={() => everywhere('noWords')} />
        </View>
      ) : null}

      {visible.length === 0 ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.edit.nothingShown')}</Text>
      ) : (
        visible.map((draft) => (
          <EntryEditor
            key={draft.id}
            draft={draft}
            match={byKanji.get(draft.kanji)}
            language={language}
            onChange={(change) => update(draft.id, change)}
          />
        ))
      )}

      {pages > 1 ? (
        <View style={styles.pager}>
          <Button size="sm" variant="secondary" label="‹" disabled={current === 0} onPress={() => setPage(current - 1)} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('import.edit.page', { page: current + 1, pages })}
          </Text>
          <Button size="sm" variant="secondary" label="›" disabled={current >= pages - 1} onPress={() => setPage(current + 1)} />
        </View>
      ) : null}
    </View>
  );
}

/** One kanji (or the words without kanji): its fields, KanjiBase's beside them, its words. */
function EntryEditor({
  draft,
  match,
  language,
  onChange,
}: {
  draft: Draft;
  match: KanjiMatch | undefined;
  language: string;
  onChange: (change: (draft: Draft) => Draft) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const kana = !draft.kanji;
  const set = (patch: Partial<Draft>) => onChange((current) => ({ ...current, ...patch }));
  const kbMeaning = match ? (match.library.meanings[language] ?? Object.values(match.library.meanings)[0] ?? '') : '';

  return (
    <View
      style={[
        styles.entry,
        { borderColor: palette.border, backgroundColor: draft.leftOut ? palette.surfaceAlt : palette.surface },
      ]}
    >
      <View style={styles.head}>
        <Text style={[kana ? styles.kanaTitle : styles.kanji, { color: palette.text }]}>
          {kana ? t('import.edit.kanaSection') : draft.kanji}
        </Text>
        <View style={styles.badges}>
          {kana ? null : match ? (
            <>
              <Badge tone="primary" label={t('import.edit.inKanjiBase')} />
              {differs(match) ? <Badge tone="warning" label={t('import.edit.differs')} /> : null}
              {match.courses.slice(0, 2).map((course) => (
                <Tag key={course} label={course} />
              ))}
            </>
          ) : (
            <Badge tone="muted" label={t('import.edit.notInKanjiBase')} />
          )}
        </View>
        <Button
          size="sm"
          variant="secondary"
          label={draft.leftOut ? t('import.edit.include') : t('import.edit.leaveOut')}
          onPress={() => set({ leftOut: !draft.leftOut })}
        />
      </View>

      {draft.leftOut ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.edit.leftOut')}</Text>
      ) : (
        <>
          {!kana ? (
            <>
              {/* -- readings -------------------------------------------- */}
              <Field
                label={t('import.edit.readings')}
                differs={Boolean(match?.readings_differ)}
                followKanjiBase={match ? draft.kbReadings : null}
                onFollow={(value) => set({ kbReadings: value })}
              >
                {match && draft.kbReadings ? (
                  <Following
                    value={readingsLine(match.library.onyomi, match.library.kunyomi, t)}
                  />
                ) : (
                  <>
                    <View style={styles.pair}>
                      <View style={styles.half}>
                        <TextField
                          label={t('import.edit.onyomi')}
                          value={draft.onyomi}
                          onChangeText={(onyomi) => set({ onyomi })}
                          placeholder={t('import.edit.onyomiPlaceholder')}
                          style={styles.compact}
                        />
                      </View>
                      <View style={styles.half}>
                        <TextField
                          label={t('import.edit.kunyomi')}
                          value={draft.kunyomi}
                          onChangeText={(kunyomi) => set({ kunyomi })}
                          placeholder={t('import.edit.kunyomiPlaceholder')}
                          style={styles.compact}
                        />
                      </View>
                    </View>
                    {match ? (
                      <KanjiBaseHas
                        value={readingsLine(match.library.onyomi, match.library.kunyomi, t)}
                        emptyHint={!draft.onyomi.trim() && !draft.kunyomi.trim()}
                        onCopy={() =>
                          set({
                            onyomi: joinReadings(match.library.onyomi),
                            kunyomi: joinReadings(match.library.kunyomi),
                          })
                        }
                      />
                    ) : null}
                  </>
                )}
              </Field>

              {/* -- meaning --------------------------------------------- */}
              <Field
                label={t('import.edit.meaning')}
                differs={Boolean(match?.meaning_differs)}
                followKanjiBase={match ? draft.kbMeaning : null}
                onFollow={(value) => set({ kbMeaning: value })}
              >
                {match && draft.kbMeaning ? (
                  <Following value={kbMeaning} />
                ) : (
                  <>
                    <TextField
                      value={draft.imi}
                      onChangeText={(imi) => set({ imi })}
                      placeholder={t('import.edit.meaningPlaceholder')}
                      accessibilityLabel={t('import.edit.meaningOf', { kanji: draft.kanji })}
                      style={styles.compact}
                    />
                    {match ? (
                      <KanjiBaseHas
                        value={kbMeaning}
                        emptyHint={!draft.imi.trim()}
                        onCopy={() => set({ imi: kbMeaning })}
                      />
                    ) : null}
                  </>
                )}
              </Field>
            </>
          ) : null}

          {/* -- words --------------------------------------------------- */}
          <Words draft={draft} match={match} language={language} onChange={onChange} />
        </>
      )}
    </View>
  );
}

/** A field group with, for a matched kanji, the Mine / KanjiBase switch. */
function Field({
  label,
  differs: different,
  followKanjiBase,
  onFollow,
  children,
}: {
  label: string;
  differs: boolean;
  /** `null`: KanjiBase does not have the kanji, so there is nothing to switch. */
  followKanjiBase: boolean | null;
  onFollow: (value: boolean) => void;
  children: React.ReactNode;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.field}>
      <View style={styles.fieldHead}>
        <Text style={[styles.label, { color: palette.textMuted }]}>{label}</Text>
        {different ? <Badge tone="warning" label={t('import.edit.fileDiffers')} /> : null}
        {followKanjiBase !== null ? (
          <OptionRow<'mine' | 'kanjibase'>
            size="sm"
            selected={followKanjiBase ? 'kanjibase' : 'mine'}
            onSelect={(value) => onFollow(value === 'kanjibase')}
            choices={[
              { value: 'mine', label: t('import.edit.mine') },
              { value: 'kanjibase', label: 'KanjiBase' },
            ]}
          />
        ) : null}
      </View>
      {children}
    </View>
  );
}

/** KanjiBase's value, taken as it is: shown, not edited. */
function Following({ value }: { value: string }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={[styles.following, { backgroundColor: palette.primarySoft }]}>
      <Text style={[styles.value, { color: palette.text }]}>{value || '—'}</Text>
      <Text style={[styles.small, { color: palette.textMuted }]}>{t('import.edit.followsKanjiBase')}</Text>
    </View>
  );
}

/** Under the learner's own fields: what KanjiBase has, and a way to start from it. */
function KanjiBaseHas({
  value,
  emptyHint,
  onCopy,
}: {
  value: string;
  /** The fields are empty: say what that means. */
  emptyHint: boolean;
  onCopy: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.kbLine}>
      <Text style={[styles.small, styles.grow, { color: palette.textMuted }]}>
        KanjiBase: <Text style={{ color: palette.text }}>{value || '—'}</Text>
        {emptyHint ? `  ·  ${t('import.edit.emptyMeansKanjiBase')}` : ''}
      </Text>
      {value ? (
        <Pressable accessibilityRole="button" onPress={onCopy}>
          <Text style={[styles.link, { color: palette.primary }]}>{t('import.edit.copyIntoMine')}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

/** The kanji's words, editable, and KanjiBase's words the file lacks, to tick in. */
function Words({
  draft,
  match,
  language,
  onChange,
}: {
  draft: Draft;
  match: KanjiMatch | undefined;
  language: string;
  onChange: (change: (draft: Draft) => Draft) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [showAll, setShowAll] = useState(false);

  const setWord = (id: string, patch: Partial<DraftWord>) =>
    onChange((current) => ({
      ...current,
      words: current.words.map((word) => (word.id === id ? { ...word, ...patch } : word)),
    }));
  const remove = (id: string) =>
    onChange((current) => ({ ...current, words: current.words.filter((word) => word.id !== id) }));
  const add = () => onChange((current) => ({ ...current, words: [...current.words, newWord()] }));
  const toggle = (id: string) =>
    onChange((current) => ({
      ...current,
      kbWords: current.kbWords.includes(id)
        ? current.kbWords.filter((item) => item !== id)
        : [...current.kbWords, id],
    }));

  const extra = match?.extra_words ?? [];
  const listed = showAll ? extra : extra.slice(0, WORDS_SHOWN);
  const allPicked = extra.length > 0 && extra.every((word) => draft.kbWords.includes(word.kb_entity_id));

  return (
    <View style={styles.field}>
      <Text style={[styles.label, { color: palette.textMuted }]}>
        {t('import.edit.words', { count: draft.words.length })}
      </Text>
      {draft.words.map((word, index) => {
        const half = Boolean(word.tango.trim()) !== Boolean(word.imi.trim());
        return (
          <View key={word.id} style={styles.wordRow}>
            <TextInput
              value={word.tango}
              onChangeText={(tango) => setWord(word.id, { tango })}
              placeholder={draft.kanji ? t('import.edit.wordPlaceholder') : t('import.edit.kanaWordPlaceholder')}
              placeholderTextColor={palette.textMuted}
              accessibilityLabel={t('import.edit.wordN', { n: index + 1 })}
              style={[
                styles.input,
                styles.wordInput,
                { color: palette.text, backgroundColor: palette.surfaceAlt, borderColor: half && !word.tango.trim() ? palette.danger : palette.border },
              ]}
            />
            <TextInput
              value={word.imi}
              onChangeText={(imi) => setWord(word.id, { imi })}
              placeholder={t('import.edit.wordMeaningPlaceholder')}
              placeholderTextColor={palette.textMuted}
              accessibilityLabel={t('import.edit.wordMeaningN', { n: index + 1 })}
              style={[
                styles.input,
                styles.meaningInput,
                { color: palette.text, backgroundColor: palette.surfaceAlt, borderColor: half && !word.imi.trim() ? palette.danger : palette.border },
              ]}
            />
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('import.edit.removeWord', { word: word.tango || String(index + 1) })}
              onPress={() => remove(word.id)}
              style={styles.remove}
            >
              <Text style={[styles.removeText, { color: palette.danger }]}>×</Text>
            </Pressable>
          </View>
        );
      })}
      {draft.words.some((word) => Boolean(word.tango.trim()) !== Boolean(word.imi.trim())) ? (
        <Text style={[styles.small, { color: palette.danger }]}>{t('import.edit.incompleteWord')}</Text>
      ) : null}
      <View style={styles.addRow}>
        <Button size="sm" variant="ghost" label={t('import.edit.addWord')} onPress={add} />
      </View>

      {extra.length ? (
        <View style={[styles.extra, { borderColor: palette.border }]}>
          <View style={styles.kbLine}>
            <Text style={[styles.label, styles.grow, { color: palette.textMuted }]}>
              {t('import.edit.kanjiBaseWords', { count: extra.length })}
            </Text>
            <Pressable
              accessibilityRole="button"
              onPress={() =>
                onChange((current) => ({
                  ...current,
                  kbWords: allPicked ? [] : extra.map((word) => word.kb_entity_id),
                }))
              }
            >
              <Text style={[styles.link, { color: palette.primary }]}>
                {allPicked ? t('import.edit.pickNone') : t('import.edit.pickAll')}
              </Text>
            </Pressable>
          </View>
          {listed.map((word) => {
            const on = draft.kbWords.includes(word.kb_entity_id);
            return (
              <Pressable
                key={word.kb_entity_id}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: on }}
                accessibilityLabel={t('import.edit.addKanjiBaseWord', { word: word.surface })}
                onPress={() => toggle(word.kb_entity_id)}
                style={styles.extraRow}
              >
                <Checkbox state={on ? 'checked' : 'unchecked'} size={16} />
                <Text style={[styles.value, { color: palette.text }]}>
                  {word.surface}
                  {word.reading !== word.surface ? ` 【${word.reading}】` : ''}
                </Text>
                <Text style={[styles.small, styles.grow, { color: palette.textMuted }]} numberOfLines={1}>
                  {(word.meanings && word.meanings[language]) || word.imi}
                </Text>
              </Pressable>
            );
          })}
          {extra.length > WORDS_SHOWN ? (
            <Pressable accessibilityRole="button" onPress={() => setShowAll(!showAll)}>
              <Text style={[styles.link, { color: palette.primary }]}>
                {showAll ? t('import.edit.showFewer') : t('import.edit.showAll', { count: extra.length })}
              </Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

function readingsLine(onyomi: string[], kunyomi: string[], t: ReturnType<typeof useI18n>['t']): string {
  const parts = [
    onyomi.length ? `${t('import.edit.onShort')} ${onyomi.join(', ')}` : '',
    kunyomi.length ? `${t('import.edit.kunShort')} ${kunyomi.join(', ')}` : '',
  ].filter(Boolean);
  return parts.join('  ·  ');
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.lg },
  toolbar: { gap: spacing.md },
  search: { maxWidth: 360 },
  compact: { paddingVertical: spacing.sm, fontSize: 15 },
  bulk: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  muted: { fontSize: 14, lineHeight: 21 },
  small: { fontSize: 13, lineHeight: 19 },
  label: { fontSize: 12, fontWeight: '700', letterSpacing: 0.4, textTransform: 'uppercase' },
  value: { fontSize: 15, lineHeight: 21 },
  link: { fontSize: 13, fontWeight: '700' },
  grow: { flex: 1 },
  entry: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.lg },
  head: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: spacing.md },
  kanji: { fontSize: 40, fontWeight: '600', lineHeight: 48 },
  kanaTitle: { fontSize: 18, fontWeight: '700' },
  badges: { flex: 1, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs, minWidth: 160 },
  field: { gap: spacing.sm },
  fieldHead: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  pair: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  half: { flexGrow: 1, flexBasis: 200 },
  following: { borderRadius: radius.sm, paddingVertical: spacing.sm, paddingHorizontal: spacing.md, gap: 2 },
  kbLine: { flexDirection: 'row', alignItems: 'baseline', flexWrap: 'wrap', gap: spacing.md },
  wordRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  input: {
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingVertical: 6,
    paddingHorizontal: spacing.md,
    fontSize: 15,
    // `outlineStyle` is a react-native-web extension; harmless on native.
    outlineStyle: 'none',
  } as any,
  wordInput: { flexGrow: 1, flexBasis: 160 },
  meaningInput: { flexGrow: 2, flexBasis: 220 },
  remove: { paddingHorizontal: spacing.sm, paddingVertical: 4 },
  removeText: { fontSize: 22, lineHeight: 24, fontWeight: '600' },
  addRow: { flexDirection: 'row' },
  extra: { borderTopWidth: 1, paddingTop: spacing.md, gap: spacing.sm },
  extraRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  pager: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.md },
});
