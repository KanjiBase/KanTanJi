import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { lessonNameOf } from '../lib/languages';
import { radius, spacing, useTheme } from '../theme';
import type { Lesson } from '../types';

type Props = {
  lessons: Lesson[];
  /** Keys of the chosen lessons. Empty means all of them. */
  selected: string[];
  onChange: (keys: string[]) => void;
  /** Something else is chosen, so no lessons is not all of them. */
  other?: boolean;
};

/** The tooltip's widest; a lesson can hold a hundred kanji. */
const TIP_WIDTH = 300;

/**
 * A course's lessons as chips that carry only the lesson's name.
 *
 * A lesson can hold a hundred kanji or more, which used to make every chip a
 * paragraph. The kanji now come up in a tooltip: on hover with a mouse, on a
 * long press on a touch screen. The first chip, "All lessons", is the same as
 * choosing none.
 */
export default function LessonPicker({ lessons, selected, onChange, other = false }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [rowWidth, setRowWidth] = useState(0);

  const toggle = (key: string) =>
    onChange(selected.includes(key) ? selected.filter((item) => item !== key) : [...selected, key]);

  return (
    <View style={styles.row} onLayout={(event) => setRowWidth(event.nativeEvent.layout.width)}>
      <Pressable
        accessibilityRole="checkbox"
        aria-checked={selected.length === 0 && !other}
        onPress={() => onChange([])}
        style={({ hovered }: any) => [
          styles.chip,
          chipColors(palette, selected.length === 0 && !other, hovered),
        ]}
      >
        <Text style={[styles.chipText, { color: palette.text }]}>{t('practice.allLessons')}</Text>
      </Pressable>
      {lessons.map((lesson) => (
        <LessonChip
          key={lesson.key}
          lesson={lesson}
          active={selected.includes(lesson.key)}
          rowWidth={rowWidth}
          onPress={() => toggle(lesson.key)}
        />
      ))}
    </View>
  );
}

function LessonChip({
  lesson,
  active,
  rowWidth,
  onPress,
}: {
  lesson: Lesson;
  active: boolean;
  rowWidth: number;
  onPress: () => void;
}) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  // How the tooltip was opened: a mouse leaving closes a hover tip, a finger
  // lifting closes a long-press one — and a click does not close either.
  const [tip, setTip] = useState<'hover' | 'press' | null>(null);
  const [x, setX] = useState(0);

  const kanji = lesson.kanji.join('');
  // Keep the tooltip inside the row: start it at the chip, and slide it left
  // as far as needed when the chip sits near the right edge.
  const width = Math.min(TIP_WIDTH, rowWidth || TIP_WIDTH);
  const left = Math.max(-x, Math.min(0, (rowWidth || width) - width - x));

  return (
    <View
      onLayout={(event) => setX(event.nativeEvent.layout.x)}
      // Lifted above its neighbours while the tooltip shows, so they do not
      // paint over it.
      style={tip ? styles.lifted : null}
    >
      <Pressable
        accessibilityRole="checkbox"
        aria-checked={active}
        accessibilityHint={kanji ? t('practice.lessonKanji', { kanji }) : undefined}
        onPress={onPress}
        onHoverIn={() => setTip('hover')}
        onHoverOut={() => setTip(null)}
        onLongPress={() => setTip('press')}
        onPressOut={() => setTip((current) => (current === 'press' ? null : current))}
        delayLongPress={350}
        style={({ hovered }: any) => [styles.chip, chipColors(palette, active, hovered)]}
      >
        <Text style={[styles.chipText, { color: palette.text }]}>{lessonNameOf(lesson, meaningLanguage)}</Text>
      </Pressable>
      {tip && kanji ? (
        <View
          pointerEvents="none"
          style={[
            styles.tip,
            { left, width, backgroundColor: palette.text, borderColor: palette.border },
          ]}
        >
          <Text style={[styles.tipTitle, { color: palette.background }]}>
            {t('practice.lessonKanjiCount', { count: lesson.kanji.length })}
          </Text>
          <Text style={[styles.tipKanji, { color: palette.background }]}>{kanji}</Text>
        </View>
      ) : null}
    </View>
  );
}

function chipColors(palette: ReturnType<typeof useTheme>['palette'], active: boolean, hovered: boolean) {
  return {
    backgroundColor: active ? palette.primarySoft : palette.surface,
    borderColor: active ? palette.primary : hovered ? palette.textMuted : palette.border,
  };
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs + 2,
    paddingHorizontal: spacing.md,
  },
  chipText: { fontSize: 14, fontWeight: '600' },
  lifted: { zIndex: 10 },
  tip: {
    position: 'absolute',
    bottom: '100%',
    marginBottom: spacing.xs,
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    gap: 2,
    shadowColor: '#000',
    shadowOpacity: 0.2,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  tipTitle: { fontSize: 11, fontWeight: '700', letterSpacing: 0.5, textTransform: 'uppercase', opacity: 0.8 },
  tipKanji: { fontSize: 18, lineHeight: 26, letterSpacing: 1 },
});
