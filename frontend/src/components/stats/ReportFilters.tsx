import React, { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { StatsWindow } from '../../api/stats';
import { CLASS_EXERCISES } from '../../exercises/registry';
import { deckToShow } from '../../hooks/useDeal';
import { useI18n, type TranslationKey } from '../../i18n';
import { lessonNameOf, titleOf } from '../../lib/languages';
import { DEFAULT_FILTER, HIDDEN, hiddenCount, type ReportFilter } from '../../lib/statsFilter';
import { countTags, tagName } from '../../lib/tags';
import { spacing, useTheme } from '../../theme';
import type { DeckDetail, DeckMeta } from '../../types';
import OptionRow from '../OptionRow';
import SearchSelect, { type SelectOption } from '../SearchSelect';
import { MISTAKE_KINDS, mistakeName } from './MistakeList';

const WINDOWS: { value: StatsWindow; key: TranslationKey }[] = [
  { value: 7, key: 'stats.window7' },
  { value: 30, key: 'stats.window30' },
  { value: 90, key: 'stats.window90' },
  { value: 365, key: 'stats.window365' },
  { value: 0, key: 'stats.windowAll' },
];
const SKILLS = ['meaning', 'reading', 'recall', 'writing'] as const;
const SOURCES = ['practice', 'homework', 'test', 'game'] as const;

export const SKILL_KEYS: Record<(typeof SKILLS)[number], TranslationKey> = {
  meaning: 'stats.skill.meaning',
  reading: 'stats.skill.reading',
  recall: 'stats.skill.recall',
  writing: 'stats.skill.writing',
};
const SOURCE_KEYS: Record<(typeof SOURCES)[number], TranslationKey> = {
  practice: 'stats.source.practice',
  homework: 'stats.source.homework',
  test: 'stats.source.test',
  game: 'stats.source.game',
};

type Props = {
  filter: ReportFilter;
  onFilter: (filter: ReportFilter) => void;
  /** The deck in effect: the remembered one may be gone. */
  deckId: string | null;
  offered: DeckMeta[];
  /** What no deck means: all of them, or what the class studies. */
  everything: string;
  /** Whose words' tags can be chosen between when no deck is: a class's. */
  tagged: string[];
};

/** What a report is about: the usual filters in a row, the rest behind "More". */
export default function ReportFilters({ filter, onFilter, deckId, offered, everything, tagged }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const hidden = hiddenCount(filter);
  const [open, setOpen] = useState(hidden > 0);
  const [decks, setDecks] = useState<DeckDetail[]>([]);

  const wanted = (deckId ? [deckId] : open ? tagged : []).join(' ');
  useEffect(() => {
    let cancelled = false;
    // A deck that cannot be read just offers no lessons and tags.
    void Promise.allSettled(wanted.split(' ').filter(Boolean).map(deckToShow)).then((found) => {
      if (!cancelled) setDecks(found.flatMap((one) => (one.status === 'fulfilled' ? [one.value] : [])));
    });
    return () => {
      cancelled = true;
    };
  }, [wanted]);

  const lessons = deckId ? (decks.find((deck) => deck.id === deckId)?.lessons ?? []) : [];
  const tags = useMemo(() => countTags(decks.flatMap((deck) => deck.entries.flatMap((entry) => entry.vocab))), [decks]);
  const set = (patch: Partial<ReportFilter>) => onFilter({ ...filter, ...patch });

  const one = (label: string, all: string, value: string | null, options: SelectOption[], onChange: (value: string | null) => void) => (
    <View style={styles.select}>
      <SearchSelect
        label={label}
        multiple={false}
        options={[{ value: '', label: all }, ...options]}
        selected={[value ?? '']}
        onChange={([next]) => onChange(next || null)}
        placeholder={all}
        searchPlaceholder={t('stats.search')}
        noMatches={t('stats.noMatches')}
      />
    </View>
  );

  return (
    <View style={styles.wrapper}>
      <View style={styles.period}>
        <Text style={[styles.label, { color: palette.textMuted }]}>{t('stats.window')}</Text>
        <OptionRow<string>
          size="sm"
          selected={String(filter.days)}
          onSelect={(value) => set({ days: Number(value) })}
          choices={WINDOWS.map((item) => ({ value: String(item.value), label: t(item.key) }))}
        />
      </View>
      <View style={styles.row}>
        {one(
          t('stats.deck'),
          everything,
          deckId,
          offered.map((deck) => ({
            value: deck.id,
            label: titleOf(deck, meaningLanguage),
            hint: deck.lesson_count ? t('stats.deckLessons', { count: deck.lesson_count }) : undefined,
          })),
          // Lessons and tags are the deck's.
          (next) => set({ deckId: next, lesson: null, tags: [] }),
        )}
        {lessons.length > 0
          ? one(
              t('stats.lesson'),
              t('stats.allLessons'),
              filter.lesson,
              lessons.map((lesson) => ({ value: lesson.key, label: lessonNameOf(lesson, meaningLanguage) })),
              (lesson) => set({ lesson }),
            )
          : null}
        {one(
          t('stats.exercise'),
          t('stats.allExercises'),
          filter.mode,
          CLASS_EXERCISES.map((exercise) => ({ value: exercise.key, label: t(exercise.labelKey) })),
          (mode) => set({ mode }),
        )}
      </View>
      {open ? (
        <View style={styles.row}>
          {one(
            t('stats.skill'),
            t('stats.allSkills'),
            filter.skill,
            SKILLS.map((skill) => ({ value: skill, label: t(SKILL_KEYS[skill]) })),
            (skill) => set({ skill }),
          )}
          {one(
            t('stats.source'),
            t('stats.allSources'),
            filter.source,
            SOURCES.map((source) => ({ value: source, label: t(SOURCE_KEYS[source]) })),
            (source) => set({ source }),
          )}
          {one(
            t('stats.kind'),
            t('stats.allKinds'),
            filter.kind,
            MISTAKE_KINDS.map((kind) => ({ value: kind, label: mistakeName(kind, t) })),
            (kind) => set({ kind }),
          )}
          {tags.length > 0 || filter.tags.length > 0 ? (
            <View style={styles.select}>
              <SearchSelect
                label={t('stats.tags')}
                options={[...new Set([...tags.map(({ tag }) => tag), ...filter.tags])].map((tag) => ({ value: tag, label: tagName(tag, t) }))}
                selected={filter.tags}
                onChange={(next) => set({ tags: next })}
                placeholder={t('stats.allTags')}
                searchPlaceholder={t('stats.search')}
                noMatches={t('stats.noMatches')}
                removeLabel={(name) => t('stats.removeTag', { name })}
              />
            </View>
          ) : null}
        </View>
      ) : null}
      <View style={styles.links}>
        <Pressable accessibilityRole="button" aria-expanded={open} onPress={() => setOpen(!open)}>
          <Text style={[styles.link, { color: palette.primary }]}>
            {open ? t('stats.fewerFilters') : hidden > 0 ? t('stats.moreFiltersOn', { count: hidden }) : t('stats.moreFilters')}
          </Text>
        </Pressable>
        {hidden > 0 || deckId || filter.lesson || filter.mode ? (
          <Pressable accessibilityRole="button" onPress={() => onFilter({ ...DEFAULT_FILTER, ...HIDDEN, days: filter.days })}>
            <Text style={[styles.link, { color: palette.primary }]}>{t('stats.clearFilters')}</Text>
          </Pressable>
        ) : null}
      </View>
      {deckId ? <Text style={[styles.hint, { color: palette.textMuted }]}>{t('stats.deckHint')}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.md },
  // Shrinks to the screen, so the period chips wrap instead of running off it.
  period: { gap: spacing.xs, maxWidth: '100%' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  select: { flexGrow: 1, flexBasis: 200, maxWidth: 420 },
  label: { fontSize: 12, fontWeight: '700' },
  links: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.lg },
  link: { fontSize: 13, fontWeight: '700' },
  hint: { fontSize: 13, lineHeight: 19 },
});
