import React from 'react';
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { useI18n } from '../i18n';
import { newLesson, type DraftLesson } from '../lib/importDraft';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';

type Props = {
  lessons: DraftLesson[];
  /** How many kanji and words each lesson (by key) holds. */
  sizes: ReadonlyMap<string, { kanji: number; words: number }>;
  /** The lessons renamed, moved or one added. */
  onChange: (lessons: DraftLesson[]) => void;
  /** A lesson removed: what was in it is then in none. */
  onRemove: (key: string) => void;
  /** In a frame headed "Lessons · n" (on a page); without, a dialog's title says what it is. */
  framed?: boolean;
};

/**
 * A deck's lessons: named, ordered, added and removed. The deck editor and
 * the import page use it for a deck of one's own, the deck builder for a
 * built deck's lessons.
 */
export default function LessonListEditor({ lessons, sizes, onChange, onRemove, framed = false }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  const rename = (key: string, name: string) =>
    onChange(lessons.map((lesson) => (lesson.key === key ? { ...lesson, name } : lesson)));
  const move = (index: number, by: number) => {
    const next = [...lessons];
    const [lesson] = next.splice(index, 1);
    next.splice(index + by, 0, lesson);
    onChange(next);
  };

  return (
    <View style={[styles.lessons, framed && [styles.framed, { borderColor: palette.border }]]}>
      {framed ? (
        <Text style={[styles.label, { color: palette.textMuted }]}>
          {t('lessons.title', { count: lessons.length })}
        </Text>
      ) : null}
      {lessons.length === 0 ? (
        <Text style={[styles.small, { color: palette.textMuted }]}>{t('lessons.none')}</Text>
      ) : (
        lessons.map((lesson, index) => {
          const size = sizes.get(lesson.key) ?? { kanji: 0, words: 0 };
          return (
            <View key={lesson.key} style={styles.lessonRow}>
              <Text style={[styles.value, { color: palette.textMuted }]}>{index + 1}.</Text>
              <View style={styles.lessonMain}>
                <TextInput
                  value={lesson.name}
                  onChangeText={(name) => rename(lesson.key, name)}
                  placeholder={t('lessons.namePlaceholder')}
                  placeholderTextColor={palette.textMuted}
                  accessibilityLabel={t('lessons.nameOf', { n: index + 1 })}
                  maxLength={128}
                  style={[
                    styles.input,
                    styles.lessonName,
                    {
                      color: palette.text,
                      backgroundColor: palette.surfaceAlt,
                      borderColor: lesson.name.trim() ? palette.border : palette.danger,
                    },
                  ]}
                />
                <Text style={[styles.small, { color: palette.textMuted }]}>
                  {t('lessons.size', { kanji: size.kanji, words: size.words })}
                </Text>
              </View>
              <View style={styles.lessonButtons}>
                <Button size="sm" variant="ghost" label="↑" disabled={index === 0} onPress={() => move(index, -1)} />
                <Button
                  size="sm"
                  variant="ghost"
                  label="↓"
                  disabled={index === lessons.length - 1}
                  onPress={() => move(index, 1)}
                />
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={t('lessons.remove', { name: lesson.name || String(index + 1) })}
                  onPress={() => onRemove(lesson.key)}
                  style={styles.remove}
                >
                  <Text style={[styles.removeText, { color: palette.danger }]}>×</Text>
                </Pressable>
              </View>
            </View>
          );
        })
      )}
      <View style={styles.addRow}>
        <Button
          size="sm"
          variant="ghost"
          label={t('lessons.add')}
          onPress={() => onChange([...lessons, newLesson(t('lessons.defaultName', { n: lessons.length + 1 }))])}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  lessons: { gap: spacing.sm },
  framed: {
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  label: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.4,
    textTransform: 'uppercase',
  },
  small: { fontSize: 13, lineHeight: 19 },
  value: { fontSize: 15, lineHeight: 21 },
  lessonRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  lessonMain: {
    flex: 1,
    minWidth: 0,
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    columnGap: spacing.sm,
    rowGap: 2,
  },
  input: {
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingVertical: 6,
    paddingHorizontal: spacing.md,
    fontSize: 15,
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  } as any,
  lessonName: { flexGrow: 1, flexBasis: 140, minWidth: 0 },
  lessonButtons: { flexDirection: 'row', alignItems: 'center' },
  remove: { paddingHorizontal: spacing.sm, paddingVertical: 4 },
  removeText: { fontSize: 22, lineHeight: 24, fontWeight: '600' },
  addRow: { flexDirection: 'row' },
});
