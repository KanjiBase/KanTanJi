import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { KanjiChoice, KanjiMatch } from '../api/decks';
import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import Checkbox from './Checkbox';
import OptionRow from './OptionRow';

/** What the learner takes from KanjiBase for one kanji. Missing = keep mine. */
export type Choice = { readings: boolean; meaning: boolean; words: Set<string> };
export type Choices = Record<string, Choice>;

/** Kanji shown per page: a long sheet can match hundreds. */
const PAGE = 20;

const empty = (): Choice => ({ readings: false, meaning: false, words: new Set() });

/** The choices as the import endpoint takes them, leaving out "keep mine". */
export function choicesToSend(matches: KanjiMatch[], choices: Choices): KanjiChoice[] {
  const out: KanjiChoice[] = [];
  for (const match of matches) {
    const choice = choices[match.kanji];
    if (!choice || (!choice.readings && !choice.meaning && choice.words.size === 0)) continue;
    const all = match.extra_words.length > 0 && match.extra_words.every((word) => choice.words.has(word.kb_entity_id));
    out.push({
      kanji: match.kanji,
      readings: choice.readings,
      meaning: choice.meaning,
      words: all ? true : [...choice.words],
    });
  }
  return out;
}

type Props = {
  matches: KanjiMatch[];
  unchanged: number;
  choices: Choices;
  onChange: (choices: Choices) => void;
};

/**
 * The imported kanji KanjiBase also has, and what to take from it.
 *
 * KanjiBase is the reviewed source the shared library comes from. For every
 * kanji where it differs from the file — other readings, another meaning, or
 * words the file does not have — the learner chooses: keep their own, or take
 * KanjiBase's. Keeping their own is the default, so an import without a look
 * here is exactly the file.
 */
export default function KanjiBaseMatches({ matches, unchanged, choices, onChange }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [page, setPage] = useState(0);

  const pages = Math.max(1, Math.ceil(matches.length / PAGE));
  const shown = matches.slice(page * PAGE, page * PAGE + PAGE);

  const update = (kanji: string, change: (choice: Choice) => Choice) =>
    onChange({ ...choices, [kanji]: change(choices[kanji] ?? empty()) });

  const everywhere = (mode: 'kanjibase' | 'mine' | 'words') => {
    if (mode === 'mine') {
      onChange({});
      return;
    }
    const next: Choices = {};
    for (const match of matches) {
      const current = choices[match.kanji] ?? empty();
      const allWords = new Set(match.extra_words.map((word) => word.kb_entity_id));
      next[match.kanji] =
        mode === 'kanjibase'
          ? { readings: match.readings_differ, meaning: match.meaning_differs, words: allWords }
          : { ...current, words: allWords };
    }
    onChange(next);
  };

  const meaningOf = (meanings: Record<string, string>) =>
    meanings[meaningLanguage] ?? Object.values(meanings)[0] ?? '';

  const readings = t('import.kb.readings');
  const differing = {
    readings: matches.filter((match) => match.readings_differ).length,
    meaning: matches.filter((match) => match.meaning_differs).length,
    words: matches.filter((match) => match.extra_words.length > 0).length,
  };

  return (
    <View style={styles.wrapper}>
      <Text style={[styles.intro, { color: palette.text }]}>
        {t('import.kb.summary', { count: matches.length + unchanged })}
      </Text>
      <Text style={[styles.muted, { color: palette.textMuted }]}>
        {[
          differing.readings ? t('import.kb.differReadings', { count: differing.readings }) : null,
          differing.meaning ? t('import.kb.differMeaning', { count: differing.meaning }) : null,
          differing.words ? t('import.kb.haveWords', { count: differing.words }) : null,
          unchanged ? t('import.kb.same', { count: unchanged }) : null,
        ]
          .filter(Boolean)
          .join(' · ')}
      </Text>
      <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.kb.explain')}</Text>

      {matches.length > 0 ? (
        <View style={styles.bulk}>
          <Button size="sm" variant="secondary" label={t('import.kb.useAll')} onPress={() => everywhere('kanjibase')} />
          <Button size="sm" variant="secondary" label={t('import.kb.addWordsAll')} onPress={() => everywhere('words')} />
          <Button size="sm" variant="secondary" label={t('import.kb.keepAll')} onPress={() => everywhere('mine')} />
        </View>
      ) : null}

      {shown.map((match) => {
        const choice = choices[match.kanji] ?? empty();
        return (
          <View key={match.kanji} style={[styles.row, { borderColor: palette.border }]}>
            <View style={styles.head}>
              <Text style={[styles.kanji, { color: palette.text }]}>{match.kanji}</Text>
              <Text style={[styles.muted, { color: palette.textMuted }]} numberOfLines={1}>
                {match.courses.join(', ')}
              </Text>
            </View>

            {match.readings_differ ? (
              <Compare
                label={readings}
                mine={[...match.file.onyomi, ...match.file.kunyomi].join(' · ')}
                theirs={[...match.library.onyomi, ...match.library.kunyomi].join(' · ')}
                useTheirs={choice.readings}
                onChange={(value) => update(match.kanji, (c) => ({ ...c, readings: value }))}
              />
            ) : null}
            {match.meaning_differs ? (
              <Compare
                label={t('import.kb.meaning')}
                mine={match.file.meaning}
                theirs={meaningOf(match.library.meanings)}
                useTheirs={choice.meaning}
                onChange={(value) => update(match.kanji, (c) => ({ ...c, meaning: value }))}
              />
            ) : null}
            {match.extra_words.length > 0 ? (
              <Words
                match={match}
                picked={choice.words}
                meaningOf={(word) => (word.meanings ? meaningOf(word.meanings) : '') || word.imi}
                onChange={(words) => update(match.kanji, (c) => ({ ...c, words }))}
              />
            ) : null}
          </View>
        );
      })}

      {pages > 1 ? (
        <View style={styles.pager}>
          <Button size="sm" variant="secondary" label="‹" disabled={page === 0} onPress={() => setPage(page - 1)} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('import.kb.page', { page: page + 1, pages })}
          </Text>
          <Button size="sm" variant="secondary" label="›" disabled={page >= pages - 1} onPress={() => setPage(page + 1)} />
        </View>
      ) : null}
    </View>
  );
}

/** One field, the file's and KanjiBase's side by side, and which to keep. */
function Compare({
  label,
  mine,
  theirs,
  useTheirs,
  onChange,
}: {
  label: string;
  mine: string;
  theirs: string;
  useTheirs: boolean;
  onChange: (useTheirs: boolean) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.field}>
      <Text style={[styles.label, { color: palette.textMuted }]}>{label}</Text>
      <View style={styles.compare}>
        <Text style={[styles.value, { color: useTheirs ? palette.textMuted : palette.text }]}>
          {t('import.kb.mine')}: {mine || '—'}
        </Text>
        <Text style={[styles.value, { color: useTheirs ? palette.text : palette.textMuted }]}>
          KanjiBase: {theirs || '—'}
        </Text>
      </View>
      <OptionRow<'mine' | 'kanjibase'>
        size="sm"
        selected={useTheirs ? 'kanjibase' : 'mine'}
        onSelect={(value) => onChange(value === 'kanjibase')}
        choices={[
          { value: 'mine', label: t('import.kb.keepMine') },
          { value: 'kanjibase', label: t('import.kb.useKanjiBase') },
        ]}
      />
    </View>
  );
}

/** KanjiBase's words the file lacks: all at once, or one by one. */
function Words({
  match,
  picked,
  meaningOf,
  onChange,
}: {
  match: KanjiMatch;
  picked: Set<string>;
  meaningOf: (word: KanjiMatch['extra_words'][number]) => string;
  onChange: (words: Set<string>) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const ids = match.extra_words.map((word) => word.kb_entity_id);
  const state = picked.size === 0 ? 'unchecked' : picked.size === ids.length ? 'checked' : 'partial';

  return (
    <View style={styles.field}>
      <View style={styles.wordsHead}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: state === 'checked' }}
          accessibilityLabel={t('import.kb.addWords', { count: ids.length, kanji: match.kanji })}
          onPress={() => onChange(state === 'checked' ? new Set() : new Set(ids))}
          style={styles.check}
        >
          <Checkbox state={state} size={18} />
          <Text style={[styles.value, { color: palette.text }]}>
            {t('import.kb.addWords', { count: ids.length, kanji: match.kanji })}
          </Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpen(!open)}>
          <Text style={[styles.link, { color: palette.primary }]}>
            {open ? t('import.kb.hideWords') : t('import.kb.showWords')}
          </Text>
        </Pressable>
      </View>
      {open
        ? match.extra_words.map((word) => {
            const on = picked.has(word.kb_entity_id);
            return (
              <Pressable
                key={word.kb_entity_id}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: on }}
                onPress={() => {
                  const next = new Set(picked);
                  if (on) next.delete(word.kb_entity_id);
                  else next.add(word.kb_entity_id);
                  onChange(next);
                }}
                style={[styles.check, styles.word]}
              >
                <Checkbox state={on ? 'checked' : 'unchecked'} size={16} />
                <Text style={[styles.value, { color: palette.text }]}>
                  {word.surface}
                  {word.reading !== word.surface ? ` 【${word.reading}】` : ''}
                </Text>
                <Text style={[styles.muted, { color: palette.textMuted }]} numberOfLines={1}>
                  {meaningOf(word)}
                </Text>
              </Pressable>
            );
          })
        : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.md },
  intro: { fontSize: 16, fontWeight: '700' },
  muted: { fontSize: 13, lineHeight: 19, flexShrink: 1 },
  bulk: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  row: { borderTopWidth: 1, paddingTop: spacing.md, gap: spacing.md },
  head: { flexDirection: 'row', alignItems: 'baseline', gap: spacing.md },
  kanji: { fontSize: 30, fontWeight: '700' },
  field: { gap: spacing.xs },
  label: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  compare: { gap: 2 },
  value: { fontSize: 14, lineHeight: 20 },
  wordsHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.md, flexWrap: 'wrap' },
  check: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexShrink: 1 },
  word: { paddingLeft: spacing.xl, paddingVertical: 2, borderRadius: radius.sm },
  link: { fontSize: 13, fontWeight: '700' },
  pager: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.md },
});
