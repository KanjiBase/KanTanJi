import React, { useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useDeckDetail } from '../../hooks/useDeckDetail';
import { useI18n } from '../../i18n';
import { lessonsGone } from '../../lib/curriculum';
import { titleOf } from '../../lib/languages';
import { countTags } from '../../lib/tags';
import { charactersOf, deckVocab } from '../../offline/generators';
import { spacing, useTheme } from '../../theme';
import type { DeckMeta, WordSelection } from '../../types';
import Banner from '../Banner';
import LessonPicker from '../LessonPicker';
import OptionRow from '../OptionRow';
import SearchSelect from '../SearchSelect';
import TagPicker from '../TagPicker';
import WordChecklist from '../WordChecklist';
import CharacterField from './CharacterField';

type By = 'lessons' | 'characters';
type Words = 'readable' | 'all' | 'picked';

type Props = {
  decks: DeckMeta[];
  deckId: string | null;
  onDeck: (deckId: string | null) => void;
  value: WordSelection;
  onChange: (value: WordSelection) => void;
  /** Sets of kanji worth offering, such as the unit's. */
  shortcuts?: { label: string; characters: string[] }[];
};

/** Which words of a deck: by lesson or by kanji, then all of them, those that can be read, or some by hand. */
export default function WordChoiceField({ decks, deckId, onDeck, value, onChange, shortcuts }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const deck = useDeckDetail(deckId);
  const order = useMemo(() => (deck ? charactersOf(deck) : []), [deck]);
  const lessons = deck?.lessons ?? [];
  const [by, setBy] = useState<By>(value.lesson_keys?.length ? 'lessons' : 'characters');
  const words: Words = value.word_ids ? 'picked' : value.readable_to ? 'readable' : 'all';

  const pool = {
    lessonKeys: value.lesson_keys, characters: value.characters, maxLevel: value.max_level, language: meaningLanguage,
  };
  const inPlay = useMemo(
    () => (deck ? deckVocab(deck, pool) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [deck, JSON.stringify(pool)],
  );
  const asked = useMemo(
    () =>
      deck
        ? deckVocab(deck, { ...pool, labels: value.labels, readableTo: value.readable_to, wordIds: value.word_ids })
        : [],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [deck, JSON.stringify(value), meaningLanguage],
  );
  const tags = useMemo(() => countTags(inPlay), [inPlay]);

  /** The last kanji chosen, up to which everything can be read. */
  const endOf = (next: WordSelection): string | null => {
    const picked = new Set([
      ...(next.characters ?? []),
      ...lessons.filter((lesson) => next.lesson_keys?.includes(lesson.key)).flatMap((lesson) => lesson.kanji),
    ]);
    return [...order].reverse().find((kanji) => picked.has(kanji)) ?? order[order.length - 1] ?? null;
  };
  const choose = (part: WordSelection) => {
    const next = { ...value, ...part };
    // What was picked by hand was picked of what is no longer chosen.
    onChange({ ...next, word_ids: next.word_ids ? [] : null, readable_to: next.readable_to ? endOf(next) : null });
  };
  const known = deck ? new Set(lessons.map((lesson) => lesson.key)) : null;

  return (
    <View style={styles.field}>
      <View style={styles.narrow}>
        <SearchSelect
          label={t('steps.deck')}
          multiple={false}
          options={decks.map((one) => ({
            value: one.id,
            label: titleOf(one, meaningLanguage),
            hint: one.is_owner ? t('home.yours') : undefined,
          }))}
          selected={deckId ? [deckId] : []}
          onChange={([id]) => onDeck(id ?? null)}
          placeholder={t('classes.addStudyPlaceholder')}
          searchPlaceholder={t('stats.deckSearch')}
          noMatches={t('stats.deckNoMatches')}
        />
      </View>
      {deck ? (
        <>
          {lessons.length > 0 && order.length > 0 ? (
            <OptionRow<By>
              size="sm"
              selected={by}
              onSelect={(next) => {
                setBy(next);
                choose({ lesson_keys: null, characters: null });
              }}
              choices={[
                { value: 'characters', label: t('steps.byCharacters') },
                { value: 'lessons', label: t('steps.byLessons') },
              ]}
            />
          ) : null}
          {lessons.length > 0 && (by === 'lessons' || order.length === 0) ? (
            <>
              {lessonsGone(value.lesson_keys, known) ? <Banner>{t('classes.lessonsGone')}</Banner> : null}
              <LessonPicker
                lessons={lessons}
                selected={(value.lesson_keys ?? []).filter((key) => known!.has(key))}
                onChange={(lesson_keys) => choose({ lesson_keys })}
              />
            </>
          ) : order.length > 0 ? (
            <CharacterField
              order={order}
              value={value.characters ?? []}
              onChange={(characters) => choose({ characters })}
              shortcuts={shortcuts}
            />
          ) : null}
          <OptionRow<Words>
            size="sm"
            selected={words}
            onSelect={(next) =>
              onChange({
                ...value,
                readable_to: next === 'readable' ? endOf(value) : null,
                word_ids: next === 'picked' ? inPlay.map((word) => word.id) : null,
              })
            }
            choices={[
              ...(order.length > 0 ? [{ value: 'readable' as const, label: t('steps.wordsReadable') }] : []),
              { value: 'all', label: t('steps.wordsAll') },
              { value: 'picked', label: t('steps.wordsPicked') },
            ]}
          />
          {words === 'picked' ? (
            <WordChecklist
              columns={2}
              words={inPlay}
              isSelected={(word) => value.word_ids!.includes(word.id)}
              onToggle={(word) =>
                onChange({
                  ...value,
                  word_ids: value.word_ids!.includes(word.id)
                    ? value.word_ids!.filter((id) => id !== word.id)
                    : [...value.word_ids!, word.id],
                })
              }
            />
          ) : tags.length > 0 ? (
            <TagPicker tags={tags} selected={value.labels ?? []} onChange={(labels) => onChange({ ...value, labels })} />
          ) : null}
          <Text style={[styles.hint, { color: asked.length > 0 ? palette.textMuted : palette.danger }]}>
            {t('steps.asks', { count: words === 'picked' ? value.word_ids!.length : asked.length })}
          </Text>
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.md },
  narrow: { width: '100%', maxWidth: 420 },
  hint: { fontSize: 14, lineHeight: 20 },
});
