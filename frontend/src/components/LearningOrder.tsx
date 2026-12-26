import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { canFollow, type LessonProgress } from '../lib/deckProgress';
import { lessonNameOf, titleOf } from '../lib/languages';
import { radius, spacing, useTheme } from '../theme';
import type { Classroom, DeckDetail, DeckMeta } from '../types';
import Button from './Button';
import Card from './Card';
import ProgressBar from './ProgressBar';
import SearchSelect from './SearchSelect';

/** How many lessons show until all are asked for: the one before the current, and what follows it. Fewer where they are under one another. */
const SHOWN = { wide: 6, narrow: 3 };

type Props = {
  decks: DeckMeta[];
  /** The order followed: the class's in a class, else the learner's own choice. */
  order: DeckDetail | null;
  lessons: LessonProgress[];
  current: string | null;
  /** The class whose order it is; then it is not the learner's to change. */
  room: Classroom | null;
  onFollow: (deckId: string | null) => void;
  onStartFrom: (lesson: string) => void;
};

/** The ground everything else stands on: the order the learner goes through, lesson by lesson, and where they are. */
export default function LearningOrder({ decks, order, lessons, current, room, onFollow, onStartFrom }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isWide } = useResponsive();
  const few = isWide ? SHOWN.wide : SHOWN.narrow;
  const [changing, setChanging] = useState(false);
  const [all, setAll] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);

  const choose = (
    <SearchSelect
      label={t('myDecks.chooseOrder')}
      multiple={false}
      options={decks.filter(canFollow).map((deck) => ({
        value: deck.id,
        label: titleOf(deck, meaningLanguage),
        hint: t('decks.lessonCount', { count: deck.lesson_count ?? 0 }),
      }))}
      selected={order && !room ? [order.id] : []}
      onChange={([id]) => {
        if (!id) return;
        onFollow(id);
        setChanging(false);
        setPicked(null);
      }}
      placeholder={t('ownDecks.choose')}
      searchPlaceholder={t('practice.searchDecks')}
      noMatches={t('deckEditor.noMatch')}
    />
  );

  if (!order) {
    return (
      <Card>
        <View style={styles.block} testID="learning-order">
          <Text style={[styles.kicker, { color: palette.textMuted }]}>{t('myDecks.order')}</Text>
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t(room ? 'myDecks.classNoOrder' : 'myDecks.noOrder')}</Text>
          {room ? null : choose}
        </View>
      </Card>
    );
  }

  const known = new Map(lessons.map((lesson) => [lesson.key, lesson.known]));
  const every = order.lessons ?? [];
  const at = current === null ? every.length : every.findIndex((lesson) => lesson.key === current);
  const from = Math.max(0, Math.min(at - 1, every.length - few));
  const shown = all ? every : every.slice(from, from + few);
  const chosen = every.find((lesson) => lesson.key === picked);

  return (
    <Card>
      <View style={styles.block} testID="learning-order">
        <View style={styles.head}>
          <View style={styles.grow}>
            <Text style={[styles.kicker, { color: palette.textMuted }]}>
              {room ? t('myDecks.orderOfClass', { name: room.name }) : t('myDecks.order')}
            </Text>
            <Text style={[styles.title, { color: palette.text }]}>{titleOf(order, meaningLanguage)}</Text>
          </View>
          {room ? null : (
            <Button size="sm" variant="secondary" label={t('myDecks.change')} onPress={() => setChanging((open) => !open)} />
          )}
        </View>
        {changing ? (
          <View style={styles.block}>
            {choose}
            <View style={styles.actions}>
              <Button
                size="sm"
                variant="ghost"
                label={t('myDecks.followNone')}
                onPress={() => {
                  onFollow(null);
                  setChanging(false);
                }}
              />
            </View>
          </View>
        ) : null}
        <Text style={[styles.hint, { color: palette.textMuted }]}>{t(room ? 'myDecks.classOrderHint' : 'myDecks.orderHint')}</Text>

        <View style={styles.lessons}>
          {shown.map((lesson) => {
            const here = lesson.key === current;
            const percent = Math.round((known.get(lesson.key) ?? 0) * 100);
            const name = lessonNameOf(lesson, meaningLanguage);
            return (
              <Pressable
                key={lesson.key}
                accessibilityRole="button"
                accessibilityLabel={t(here ? 'myDecks.lessonHere' : 'myDecks.lesson', { name, percent })}
                disabled={room !== null}
                onPress={() => setPicked(picked === lesson.key ? null : lesson.key)}
                style={({ hovered }: any) => [
                  styles.lesson,
                  {
                    borderColor: here || picked === lesson.key ? palette.primary : palette.border,
                    backgroundColor: here ? palette.primarySoft : hovered && !room ? palette.surfaceAlt : palette.surface,
                  },
                ]}
              >
                <View style={styles.lessonHead}>
                  <Text style={[styles.lessonName, { color: palette.text }]} numberOfLines={1}>
                    {name}
                  </Text>
                  <Text style={[styles.small, { color: here ? palette.primary : palette.textMuted }]}>
                    {here ? t('myDecks.here') : `${percent} %`}
                  </Text>
                </View>
                <Text style={[styles.small, { color: palette.textMuted }]} numberOfLines={1}>
                  {lesson.kanji.join(' ')}
                </Text>
                <ProgressBar value={percent} total={100} />
              </Pressable>
            );
          })}
        </View>
        {current === null ? <Text style={[styles.hint, { color: palette.textMuted }]}>{t('myDecks.finished')}</Text> : null}
        <View style={styles.actions}>
          {chosen ? (
            <Button
              size="sm"
              label={t('myDecks.startFrom', { name: lessonNameOf(chosen, meaningLanguage) })}
              onPress={() => {
                onStartFrom(chosen.key);
                setPicked(null);
              }}
            />
          ) : null}
          {every.length > few ? (
            <Button
              size="sm"
              variant="ghost"
              label={all ? t('myDecks.fewerLessons') : t('myDecks.allLessons', { count: every.length })}
              onPress={() => setAll((open) => !open)}
            />
          ) : null}
        </View>
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  head: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start', gap: spacing.md },
  grow: { flexGrow: 1, flexShrink: 1, flexBasis: 200, gap: 2 },
  kicker: { fontSize: 13, fontWeight: '600' },
  title: { fontSize: 20, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 21 },
  lessons: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  lesson: {
    flexGrow: 1,
    flexShrink: 1,
    flexBasis: 200,
    maxWidth: 420,
    gap: spacing.xs,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  lessonHead: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.sm },
  lessonName: { fontSize: 15, fontWeight: '700', flexShrink: 1 },
  small: { fontSize: 13 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
