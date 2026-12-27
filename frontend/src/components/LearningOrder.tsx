import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { isLearned, kanjiIn, unitTitle, type Unit } from '../lib/deckUnits';
import { coverageNote, titleOf } from '../lib/languages';
import { wrappingText } from '../lib/layout';
import { radius, spacing, useTheme } from '../theme';
import type { Classroom, DeckDetail } from '../types';
import Button from './Button';
import Card from './Card';
import ProgressBar from './ProgressBar';
import { Tag } from './TaskCard';
import Toggle from './Toggle';

/** How many decks show until all are asked for: the one before those being learned, and what follows. */
const SHOWN = { wide: 6, narrow: 3 };

type Props = {
  order: DeckDetail;
  units: Unit[];
  /** The share of each deck that is known, by its key. */
  known: ReadonlyMap<string, number>;
  active: ReadonlySet<string>;
  /** The kanji the learner starts from. */
  start: string | null;
  /** What it is here, above its name, and what that means. */
  kicker: string;
  hint: string;
  note?: string;
  /** The class whose order it is; then which decks are learned is not the learner's to say. */
  room: Classroom | null;
  onActive: (unit: Unit, on: boolean) => void;
  onPractise: (unit: Unit) => void;
  onOpen: (unit: Unit) => void;
};

/** A group of decks, such as the order everything else stands on: how much of each is known, and which are being learned. */
export default function LearningOrder({ order, units, known, active, start, room, kicker, hint, note, onActive, onPractise, onOpen }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isWide } = useResponsive();
  const [all, setAll] = useState(false);
  const few = isWide ? SHOWN.wide : SHOWN.narrow;

  const first = Math.max(0, units.findIndex((unit) => active.has(unit.key)));
  const from = Math.max(0, Math.min(first - 1, units.length - few));
  const shown = all ? units : units.slice(from, from + few);
  const text = [styles.hint, { color: palette.textMuted }];
  const coverage = coverageNote(order, meaningLanguage, t);

  return (
    <Card>
      <View style={styles.block} testID={`order-${order.id}`}>
        <View>
          <Text style={[styles.kicker, { color: palette.textMuted }]}>{kicker}</Text>
          <Text style={[styles.title, { color: palette.text }]}>{titleOf(order, meaningLanguage)}</Text>
        </View>
        <Text style={text}>{hint}</Text>
        {coverage ? <Text style={text}>{coverage}</Text> : null}

        {shown.map((unit) => {
          const title = unitTitle(unit, meaningLanguage);
          const share = known.get(unit.key) ?? 0;
          const percent = Math.round(share * 100);
          const learning = active.has(unit.key);
          return (
            <View
              key={unit.key}
              testID={`unit-${title}`}
              style={[
                styles.unit,
                {
                  borderColor: learning ? palette.primary : palette.border,
                  backgroundColor: learning ? palette.primarySoft : palette.surface,
                },
              ]}
            >
              <View style={styles.about}>
                <View style={styles.head}>
                  <Pressable accessibilityRole="link" accessibilityLabel={t('myDecks.open', { name: title })} onPress={() => onOpen(unit)}>
                    <Text style={[styles.name, { color: palette.primary }]}>{title}</Text>
                  </Pressable>
                  {isLearned(share) ? <Tag label={t('myDecks.learned')} /> : null}
                  {start && kanjiIn(unit).includes(start) ? <Tag label={t('myDecks.startHere', { kanji: start })} /> : null}
                </View>
                <Text style={text} numberOfLines={1}>
                  {kanjiIn(unit).join(' ')}
                </Text>
                <View style={styles.progress}>
                  <View style={styles.bar}>
                    <ProgressBar value={percent} total={100} />
                  </View>
                  <Text style={text}>{t('myDecks.known', { percent })}</Text>
                </View>
              </View>
              <View style={styles.actions}>
                {room ? (
                  learning ? <Tag label={t('myDecks.classHere')} /> : null
                ) : (
                  <Toggle
                    on={learning}
                    label={t('myDecks.learning')}
                    accessibilityLabel={t('myDecks.learningOf', { name: title })}
                    onChange={(on) => onActive(unit, on)}
                  />
                )}
                <Button size="sm" variant="ghost" label={t('myDecks.practise')} onPress={() => onPractise(unit)} />
              </View>
            </View>
          );
        })}
        {units.length > few ? (
          <View style={styles.actions}>
            <Button
              size="sm"
              variant="ghost"
              label={all ? t('myDecks.fewerLessons') : t('myDecks.allLessons', { count: units.length })}
              onPress={() => setAll((open) => !open)}
            />
          </View>
        ) : null}
        {note ? <Text style={text}>{note}</Text> : null}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  kicker: { fontSize: 13, fontWeight: '600' },
  title: { fontSize: 20, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  unit: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  about: { ...wrappingText(240), gap: spacing.xs },
  head: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  name: { fontSize: 16, fontWeight: '700' },
  progress: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, maxWidth: 420 },
  bar: { flex: 1 },
  actions: { maxWidth: '100%', flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
});
