import React from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { lessonNameOf, titleOf } from '../../lib/languages';
import { lessonsGone, partsDone } from '../../lib/curriculum';
import { dayWhen, isPast, shortWhen } from '../../lib/when';
import { spacing, useTheme } from '../../theme';
import type { ClassUnit, Lesson, UnitItem } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Card from '../Card';
import { Badge } from '../TaskCard';

type Props = {
  unit: ClassUnit;
  /** Of the decks in it, by deck id. */
  lessons: Record<string, Lesson[]>;
  /** How many are in the class, for its teacher. */
  students?: number;
  expanded: boolean;
  onToggle: () => void;
  /** Practise these lessons (none is the whole deck). */
  onPractise?: (deckId: string, lessonKeys: string[]) => void;
  /** Homework or a test in it, drawn in place of its line. */
  renderWork?: (item: UnitItem) => React.ReactNode;
  /** The teacher's buttons. */
  actions?: React.ReactNode;
};

/** One unit of a curriculum: when it opens, and once it has, what is in it. */
export default function UnitCard({ unit, lessons, students, expanded, onToggle, onPractise, renderWork, actions }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const count = (kind: UnitItem['kind']) => unit.items.filter((item) => item.kind === kind).length;
  const summary = [
    count('lessons') ? t('curriculum.countDecks', { count: count('lessons') }) : null,
    count('homework') ? t('curriculum.countHomework', { count: count('homework') }) : null,
    count('test') ? t('curriculum.countTests', { count: count('test') }) : null,
    count('note') ? t('curriculum.countNotes', { count: count('note') }) : null,
  ].filter(Boolean);
  const parts = partsDone(unit);
  const allDone = parts !== null && parts.done === parts.total;
  const overdue = unit.opening === 'at' && !unit.is_open && isPast(unit.opens_at);

  return (
    <Card style={[styles.card, unit.is_current ? { borderColor: palette.primary, borderWidth: 2 } : {}]}>
      <View style={styles.head}>
        <View style={styles.headText}>
          <View style={styles.titleRow}>
            <Text style={[styles.title, { color: unit.is_open ? palette.text : palette.textMuted }]}>
              {unit.is_open ? unit.title : `🔒 ${unit.title}`}
            </Text>
            {unit.is_current ? <Badge tone="primary" label={t('curriculum.now')} /> : null}
            {allDone ? <Badge tone="success" label={t('curriculum.done')} /> : null}
          </View>
          {unit.opening === 'at' && unit.opens_at ? (
            <Text style={[styles.meta, { color: palette.textMuted }]}>
              {t(unit.is_open ? 'curriculum.opened' : overdue ? 'curriculum.opensOnSync' : 'curriculum.opens', {
                when: dayWhen(unit.opens_at, language),
              })}
            </Text>
          ) : unit.opening === 'later' ? (
            <Text style={[styles.meta, { color: palette.textMuted }]}>{t('curriculum.noDate')}</Text>
          ) : null}
          {parts && !allDone ? (
            <Text style={[styles.meta, { color: palette.textMuted }]}>{t('curriculum.partsDone', parts)}</Text>
          ) : null}
          {unit.finished_count != null && students ? (
            <Text style={[styles.meta, { color: palette.textMuted }]}>
              {t('curriculum.finishedBy', { count: unit.finished_count, total: students })}
            </Text>
          ) : null}
          {summary.length > 0 && !expanded ? (
            <Text style={[styles.meta, { color: palette.textMuted }]}>{summary.join(' · ')}</Text>
          ) : null}
        </View>
        {unit.items.length > 0 ? (
          <Button
            size="sm"
            variant="ghost"
            label={expanded ? t('curriculum.hide') : t('curriculum.show')}
            accessibilityLabel={`${expanded ? t('curriculum.hide') : t('curriculum.show')}: ${unit.title}`}
            onPress={onToggle}
          />
        ) : null}
      </View>

      {expanded
        ? unit.items.map((item) => (
            <React.Fragment key={item.id}>
              {item.kind === 'lessons' ? (
                <LessonsItem item={item} all={lessons[item.deck_id!]} onPractise={unit.is_open ? onPractise : undefined} />
              ) : item.kind === 'note' ? (
                <NoteItem item={item} />
              ) : (
                (renderWork?.(item) ?? (
                  <View style={styles.item}>
                    <Text style={[styles.name, { color: palette.text }]}>
                      {`${item.kind === 'homework' ? t('curriculum.homework') : t('curriculum.test')}: ${item.title}`}
                    </Text>
                    {item.due_at ? (
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        {t('curriculum.due', { when: shortWhen(item.due_at, language) })}
                      </Text>
                    ) : null}
                  </View>
                ))
              )}
            </React.Fragment>
          ))
        : null}
      {actions ? <View style={styles.actions}>{actions}</View> : null}
    </Card>
  );
}

function LessonsItem({
  item,
  all,
  onPractise,
}: {
  item: UnitItem;
  all: Lesson[] | undefined;
  onPractise?: Props['onPractise'];
}) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const known = all ? new Set(all.map((lesson) => lesson.key)) : null;
  const covered = (all ?? []).filter((lesson) => item.lesson_keys?.includes(lesson.key));
  const gone = lessonsGone(item.lesson_keys, known);
  const title = titleOf(item, meaningLanguage);

  return (
    <View style={styles.lessons}>
      <View style={styles.item}>
        <Text style={[styles.name, { color: palette.text }]}>{title}</Text>
        {!item.available ? <Banner>{t('classes.studyUnavailable')}</Banner> : null}
        {gone ? (
          <Banner>{t('classes.lessonsGone')}</Banner>
        ) : (
          <Text style={[styles.meta, { color: palette.textMuted }]}>
            {!item.lesson_keys
              ? t('classes.wholeDeck')
              : covered.length > 0
                ? covered.map((lesson) => lessonNameOf(lesson, meaningLanguage)).join(', ')
                : t('decks.lessonCount', { count: item.lesson_keys.length })}
          </Text>
        )}
        {item.total != null ? (
          <Text style={[styles.meta, { color: (item.done ?? 0) >= item.total ? palette.success : palette.textMuted }]}>
            {t('curriculum.wordsDone', { done: item.done ?? 0, total: item.total })}
          </Text>
        ) : null}
      </View>
      {onPractise && item.available && !gone ? (
        <Button
          size="sm"
          label={t('curriculum.practise')}
          accessibilityLabel={`${t('curriculum.practise')}: ${title}`}
          onPress={() =>
            onPractise(item.deck_id!, item.lesson_keys?.filter((key) => !known || known.has(key)) ?? [])
          }
        />
      ) : null}
    </View>
  );
}

function NoteItem({ item }: { item: UnitItem }) {
  const { palette } = useTheme();
  return (
    <View style={styles.item}>
      {item.title ? <Text style={[styles.name, { color: palette.text }]}>{item.title}</Text> : null}
      {item.text ? <Text style={[styles.text, { color: palette.text }]}>{item.text}</Text> : null}
      {item.url ? (
        <Text
          accessibilityRole="link"
          onPress={() => void Linking.openURL(item.url!)}
          style={[styles.link, { color: palette.primary }]}
        >
          {item.url}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { padding: spacing.lg, gap: spacing.md },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  headText: { flex: 1, minWidth: 0, gap: spacing.xs },
  titleRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  title: { fontSize: 17, fontWeight: '700', flexShrink: 1 },
  meta: { fontSize: 14, lineHeight: 20 },
  item: { flexShrink: 1, flexGrow: 1, gap: 2 },
  lessons: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  name: { fontSize: 15, fontWeight: '600' },
  text: { fontSize: 15, lineHeight: 22 },
  link: { fontSize: 15, textDecorationLine: 'underline' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
});
