import React, { useRef, useState } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
  type ViewInstance,
} from 'react-native';

import { useI18n } from '../i18n';
import { MIXED, type LessonValue } from '../lib/customLessons';
import type { DraftLesson } from '../lib/importDraft';
import { radius, spacing, useTheme } from '../theme';
import PopupBackdrop from './PopupBackdrop';

type Props = {
  lessons: DraftLesson[];
  /** What it is in now: a lesson's key, none, or several (`MIXED`). */
  value: LessonValue;
  onChange: (key: string | null) => void;
  /** Opens the deck's lessons, to name or add them. */
  onEdit: () => void;
  /** What it is the lesson of, for a screen reader: "Lesson of 日". */
  label: string;
  /** `row`: a strip across a kanji tile. `chip`: a small pill beside a heading. */
  variant?: 'row' | 'chip';
};

/** Below this much room under the button, the menu opens upwards instead. */
const MENU_HEIGHT = 320;

/**
 * A dropdown for the lesson something is in: the lesson's name, which opens
 * the deck's lessons to pick from, "No lesson", and a way to edit them.
 *
 * The menu is drawn in a `Modal` placed at the button (as `SearchSelect`'s
 * is): react-native-web gives every view its own stacking context, so a menu
 * positioned inside a tile would be painted over by the next tile.
 */
export default function LessonMenu({ lessons, value, onChange, onEdit, label, variant = 'row' }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const window = useWindowDimensions();
  const anchor = useRef<ViewInstance>(null);
  const [frame, setFrame] = useState<{ x: number; y: number; width: number; height: number } | null>(null);

  const nameOf = (lesson: DraftLesson, index: number) => lesson.name.trim() || String(index + 1);
  const index = lessons.findIndex((lesson) => lesson.key === value);
  const shown =
    value === MIXED ? t('lessons.several') : index >= 0 ? nameOf(lessons[index], index) : t('lessons.noLesson');
  const inOne = index >= 0;

  const open = () =>
    anchor.current?.measureInWindow((x, y, width, height) => setFrame({ x, y, width, height }));
  const close = () => setFrame(null);
  const pick = (key: string | null) => {
    close();
    onChange(key);
  };

  // Open downwards when there is room, upwards when the button sits low.
  const below = frame ? window.height - (frame.y + frame.height) : 0;
  const upwards = frame !== null && below < MENU_HEIGHT && frame.y > below;
  const menuWidth = frame ? Math.max(frame.width, Math.min(240, window.width - 2 * spacing.lg)) : 0;
  const menuLeft = frame ? Math.max(spacing.sm, Math.min(frame.x, window.width - menuWidth - spacing.sm)) : 0;

  const options: { key: string | null; label: string }[] = [
    ...lessons.map((lesson, at) => ({ key: lesson.key as string | null, label: nameOf(lesson, at) })),
    { key: null, label: t('lessons.noLesson') },
  ];

  return (
    <>
      <Pressable
        ref={anchor}
        accessibilityRole="button"
        accessibilityLabel={`${label}: ${shown}`}
        accessibilityState={{ expanded: frame !== null }}
        onPress={open}
        style={({ hovered }: any) =>
          variant === 'row'
            ? [
                styles.row,
                { borderTopColor: palette.border },
                (hovered || frame) && { backgroundColor: palette.surfaceAlt },
              ]
            : [
                styles.chip,
                {
                  borderColor: hovered || frame ? palette.primary : palette.border,
                  backgroundColor: palette.surfaceAlt,
                },
              ]
        }
      >
        <Text
          style={[
            variant === 'row' ? styles.rowText : styles.chipText,
            { color: inOne ? palette.text : palette.textMuted },
          ]}
          numberOfLines={1}
        >
          {shown}
        </Text>
        <Text style={[styles.caret, { color: palette.textMuted }]}>▾</Text>
      </Pressable>

      <Modal visible={frame !== null} transparent animationType="none" onRequestClose={close}>
        <View style={styles.backdrop}>
          {/* Before the backdrop, and where the focus starts: see PopupBackdrop. */}
          {frame ? (
            <View
              tabIndex={-1}
              style={[
                styles.menu,
                {
                  backgroundColor: palette.surface,
                  borderColor: palette.border,
                  left: menuLeft,
                  width: menuWidth,
                  maxHeight: MENU_HEIGHT,
                },
                upwards ? { bottom: window.height - frame.y + 4 } : { top: frame.y + frame.height + 4 },
              ]}
            >
              <ScrollView style={styles.list}>
                {options.map((option) => {
                  const chosen = value !== MIXED && option.key === value;
                  return (
                    <Pressable
                      key={option.key ?? '*none'}
                      accessibilityRole="radio"
                      accessibilityState={{ selected: chosen }}
                      onPress={() => pick(option.key)}
                      style={({ hovered }: any) => [
                        styles.option,
                        {
                          backgroundColor: hovered
                            ? palette.surfaceAlt
                            : chosen
                              ? palette.primarySoft
                              : 'transparent',
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.optionLabel,
                          { color: option.key === null ? palette.textMuted : palette.text },
                        ]}
                        numberOfLines={2}
                      >
                        {option.label}
                      </Text>
                      {chosen ? <Text style={[styles.tick, { color: palette.primary }]}>✓</Text> : null}
                    </Pressable>
                  );
                })}
              </ScrollView>
              <Pressable
                accessibilityRole="button"
                onPress={() => {
                  close();
                  onEdit();
                }}
                style={({ hovered }: any) => [
                  styles.option,
                  styles.edit,
                  { borderTopColor: palette.border },
                  hovered && { backgroundColor: palette.surfaceAlt },
                ]}
              >
                <Text style={[styles.optionLabel, { color: palette.primary }]}>{t('lessons.edit')}</Text>
              </Pressable>
            </View>
          ) : null}
          <PopupBackdrop onClose={close} />
        </View>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
    borderTopWidth: 1,
    paddingVertical: 4,
    paddingHorizontal: spacing.xs,
  },
  rowText: { fontSize: 11, fontWeight: '600', flexShrink: 1 },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    alignSelf: 'flex-start',
    maxWidth: '100%',
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 3,
  },
  chipText: { fontSize: 13, fontWeight: '600', flexShrink: 1 },
  caret: { fontSize: 11 },
  backdrop: { flex: 1 },
  menu: {
    position: 'absolute',
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.xs,
    shadowColor: '#000',
    shadowOpacity: 0.18,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 6 },
    elevation: 8,
    // Above the backdrop, which comes after it; no focus ring around it (web
    // only: on a View, native React Native rejects `none` and logs an error).
    zIndex: 1,
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  },
  list: { flexGrow: 0, flexShrink: 1 },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  optionLabel: { flex: 1, minWidth: 0, fontSize: 15, fontWeight: '600' },
  tick: { fontSize: 15, fontWeight: '800' },
  edit: { borderTopWidth: 1, borderRadius: 0, marginTop: spacing.xs },
});
