import React, { useCallback, useMemo, useState } from 'react';
import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';

import { useResponsive } from '../hooks/useResponsive';
import { useI18n, type TranslationKey } from '../i18n';
import { filterRows, sortRows, type EntryRow, type RowFilter, type SortBy, type Sorting } from '../lib/deckRows';
import { wrappingText } from '../lib/layout';
import { LEVELS } from '../lib/memory';
import { shortTagName, tagName } from '../lib/tags';
import { spacing, useTheme } from '../theme';
import Checkbox from './Checkbox';
import OptionRow from './OptionRow';
import { WIDE_CONTENT_MAX_WIDTH } from './Screen';
import { Tag } from './TaskCard';
import Tabs from './Tabs';
import TextField from './TextField';

export type RowsTab = 'words' | 'kanji';

const COLUMNS: { by: SortBy; label: TranslationKey }[] = [
  { by: 'title', label: 'rows.word' },
  { by: 'meaning', label: 'rows.meaning' },
  { by: 'part', label: 'rows.part' },
  { by: 'level', label: 'rows.level' },
  { by: 'last', label: 'rows.last' },
];
const SORTS: { by: SortBy; label: TranslationKey }[] = [
  { by: 'place', label: 'rows.place' },
  ...COLUMNS,
  { by: 'reading', label: 'rows.reading' },
  { by: 'tags', label: 'rows.tags' },
];
const FILTERS: Record<RowFilter, TranslationKey> = {
  all: 'rows.all',
  new: 'rows.new',
  kanjibase: 'rows.kanjibase',
  mine: 'rows.mine',
  flagged: 'rows.flagged',
};

/** What is looked at and chosen among the rows of one page. */
export function useRows(rows: Record<RowsTab, EntryRow[]>) {
  const { t } = useI18n();
  const [tab, setTab] = useState<RowsTab>('words');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<RowFilter>('all');
  const [sorting, setSorting] = useState<Sorting>({ by: 'place', down: false });
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const shown = useMemo(
    () => sortRows(filterRows(rows[tab], query, filter, (tag) => tagName(tag, t)), sorting),
    [rows, tab, query, filter, sorting, t],
  );
  // One deleted, or hidden by the search, is not acted on unseen.
  const chosen = useMemo(() => shown.filter((row) => picked.has(row.key)), [shown, picked]);
  return {
    rows, tab, query, setQuery, filter, setFilter, sorting, setSorting, shown, chosen, picked, setPicked,
    setTab: (next: RowsTab) => {
      setTab(next);
      setPicked(new Set());
      setFilter('all');
    },
  };
}
export type RowsState = ReturnType<typeof useRows>;

type Props = {
  state: RowsState;
  /** Above the rows, scrolling with them. */
  header?: React.ReactNode;
  /** Beside the search: ways to add something. */
  tools?: React.ReactNode;
  /** Kept in view under them. */
  footer?: React.ReactNode;
  /** The filters worth offering here. */
  filters: RowFilter[];
  onOpen: (row: EntryRow) => void;
};

/** A page of a deck's words or kanji, one to a row, however many there are. */
export default function RowsPage({ state, header, tools, footer, filters, onOpen }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { width } = useResponsive();
  const table = width >= 900;
  const { rows, tab, shown, chosen, picked, setPicked, sorting, setSorting } = state;

  const toggle = useCallback(
    (key: string) =>
      setPicked((now) => {
        const next = new Set(now);
        if (!next.delete(key)) next.add(key);
        return next;
      }),
    [setPicked],
  );
  const sortBy = (by: SortBy) => setSorting({ by, down: sorting.by === by ? !sorting.down : false });
  const allState = chosen.length === 0 ? 'unchecked' : chosen.length === shown.length ? 'checked' : 'partial';
  const day = useMemo(() => new Intl.DateTimeFormat(language, { day: 'numeric', month: 'numeric', year: '2-digit' }), [language]);

  const renderItem = useCallback(
    ({ item }: { item: EntryRow }) => (
      <Row row={item} table={table} kanji={tab === 'kanji'} picked={picked.has(item.key)} day={day} onToggle={toggle} onOpen={onOpen} />
    ),
    [table, tab, picked, day, toggle, onOpen],
  );

  return (
    <View style={[styles.page, { backgroundColor: palette.background }]}>
      <FlatList
        data={shown}
        keyExtractor={(row) => row.key}
        renderItem={renderItem}
        initialNumToRender={20}
        windowSize={9}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={styles.content}
        ListHeaderComponent={
          <View style={styles.header}>
            {header}
            <Tabs<RowsTab>
              tabs={[
                { value: 'words', label: t('rows.words', { count: rows.words.length }) },
                { value: 'kanji', label: t('rows.kanji', { count: rows.kanji.length }) },
              ]}
              selected={tab}
              onSelect={state.setTab}
            />
            <View style={styles.tools}>
              <View style={styles.search}>
                <TextField
                  value={state.query}
                  onChangeText={state.setQuery}
                  placeholder={t('rows.search')}
                  accessibilityLabel={t('rows.search')}
                  autoCorrect={false}
                  autoCapitalize="none"
                  style={styles.searchInput}
                />
              </View>
              {tools}
            </View>
            <OptionRow<RowFilter>
              size="sm"
              selected={state.filter}
              onSelect={state.setFilter}
              choices={filters.map((value) => ({ value, label: t(FILTERS[value]) }))}
            />
            {table ? null : (
              <View style={styles.sorts}>
                <Text style={[styles.hint, { color: palette.textMuted }]}>{t('rows.sortBy')}</Text>
                {SORTS.map(({ by, label }) => (
                  <SortButton key={by} label={t(label)} sorting={sorting.by === by ? sorting : null} onPress={() => sortBy(by)} />
                ))}
              </View>
            )}
            <View style={[styles.row, styles.heads, { borderColor: palette.border }]}>
              <Pressable
                accessibilityRole="checkbox"
                accessibilityLabel={t('rows.pickAll')}
                aria-checked={allState === 'partial' ? 'mixed' : allState === 'checked'}
                hitSlop={8}
                onPress={() => setPicked(new Set(chosen.length === shown.length ? [] : shown.map((row) => row.key)))}
              >
                <Checkbox state={allState} size={20} />
              </Pressable>
              {table ? (
                COLUMNS.map(({ by, label }) => (
                  <View key={by} style={COLUMN[by]}>
                    <SortButton
                      label={t(by === 'title' && tab === 'kanji' ? 'rows.kanjiColumn' : label)}
                      sorting={sorting.by === by ? sorting : null}
                      onPress={() => sortBy(by)}
                    />
                  </View>
                ))
              ) : (
                <Text style={[styles.hint, { color: palette.textMuted }]}>{t('rows.shown', { count: shown.length })}</Text>
              )}
            </View>
          </View>
        }
        ListEmptyComponent={
          <View style={styles.header}>
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t(rows[tab].length ? 'rows.noMatch' : 'rows.none')}</Text>
          </View>
        }
      />
      {footer}
    </View>
  );
}

function SortButton({ label, sorting, onPress }: { label: string; sorting: Sorting | null; onPress: () => void }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={t('rows.sort', { by: label })}
      aria-selected={sorting !== null}
      hitSlop={6}
      onPress={onPress}
    >
      <Text style={[styles.head, { color: sorting ? palette.primary : palette.textMuted }]}>
        {label}
        {sorting ? (sorting.down ? ' ↓' : ' ↑') : ''}
      </Text>
    </Pressable>
  );
}

type RowProps = {
  row: EntryRow;
  table: boolean;
  kanji: boolean;
  picked: boolean;
  day: Intl.DateTimeFormat;
  onToggle: (key: string) => void;
  onOpen: (row: EntryRow) => void;
};

const Row = React.memo(function Row({ row, table, kanji, picked, day, onToggle, onOpen }: RowProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const muted = [styles.hint, { color: palette.textMuted }];
  const name = row.title || t('rows.untitled');
  const level = row.level === null ? t('rows.neverPractised') : t(`memory.level${LEVELS[row.level]}` as TranslationKey);
  const title = (
    <Text style={[styles.title, kanji && styles.kanji, { color: row.flagged && !kanji ? palette.danger : palette.text }, row.out && styles.out]}>
      {name}
      {row.reading && row.reading !== row.title ? <Text style={styles.reading}>{`  ${row.reading}`}</Text> : null}
    </Text>
  );
  const tags = (
    <View style={styles.tags}>
      {row.kanjibase ? <Tag label="KanjiBase" /> : null}
      {row.tags.slice(0, 3).map((tag) => (
        <Tag key={tag} label={shortTagName(tag, t)} />
      ))}
      {row.tags.length > 3 ? <Text style={muted}>+{row.tags.length - 3}</Text> : null}
    </View>
  );
  const last = row.lastAt ? day.format(new Date(row.lastAt)) : '';

  return (
    <View style={styles.line}>
      <View style={[styles.row, { borderColor: palette.border, backgroundColor: picked ? palette.primarySoft : palette.surface }]}>
        <Pressable accessibilityRole="checkbox" accessibilityLabel={t('rows.pick', { name })} aria-checked={picked} hitSlop={12} onPress={() => onToggle(row.key)}>
          <Checkbox state={picked ? 'checked' : 'unchecked'} size={20} />
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t('rows.open', { name })}
          onPress={() => onOpen(row)}
          style={[styles.open, table && styles.cells]}
        >
          {table ? (
            <>
              <View style={COLUMN.title}>{title}</View>
              <View style={COLUMN.meaning}>
                <Text style={[styles.text, { color: palette.text }]} numberOfLines={2}>{row.meaning || '—'}</Text>
                {tags}
              </View>
              <Text style={[muted, COLUMN.part]} numberOfLines={2}>{row.part}</Text>
              <Text style={[muted, COLUMN.level]}>{level}</Text>
              <Text style={[muted, COLUMN.last]}>{last}</Text>
            </>
          ) : (
            <>
              <View style={styles.top}>
                <View style={styles.open}>{title}</View>
                <Text style={muted}>{level}</Text>
              </View>
              <Text style={muted} numberOfLines={1}>
                {[row.meaning, /^\d+$/.test(row.part) ? `${t('rows.part')} ${row.part}` : row.part].filter(Boolean).join(' · ') || '—'}
              </Text>
            </>
          )}
        </Pressable>
      </View>
    </View>
  );
});

const cell = (flex: number) => ({ flexGrow: flex, flexShrink: 1, flexBasis: 0, minWidth: 0 });
const COLUMN: Record<string, object> = { title: cell(3), meaning: cell(4), part: cell(2), level: cell(1.4), last: cell(1) };

const centred = { width: '100%', maxWidth: WIDE_CONTENT_MAX_WIDTH, alignSelf: 'center' } as const;
const styles = StyleSheet.create({
  page: { flex: 1 },
  content: { paddingHorizontal: spacing.lg, paddingVertical: spacing.xl },
  header: { ...centred, gap: spacing.lg },
  line: centred,
  tools: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  search: wrappingText(240),
  searchInput: { paddingVertical: spacing.sm },
  sorts: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, borderBottomWidth: 1, paddingVertical: spacing.sm, paddingHorizontal: spacing.md },
  heads: { borderBottomWidth: 2 },
  head: { fontSize: 13, fontWeight: '700' },
  open: { flex: 1, minWidth: 0 },
  cells: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  top: { flexDirection: 'row', alignItems: 'baseline', gap: spacing.md },
  title: { fontSize: 17, fontWeight: '600', lineHeight: 24 },
  kanji: { fontSize: 22, lineHeight: 30 },
  reading: { fontSize: 14, fontWeight: '400' },
  out: { textDecorationLine: 'line-through', opacity: 0.6 },
  text: { fontSize: 15, lineHeight: 21 },
  hint: { fontSize: 13, lineHeight: 19 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
});
