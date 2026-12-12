import React, { useMemo, useRef, useState } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  useWindowDimensions,
  type ViewInstance,
} from 'react-native';

import { radius, spacing, useTheme } from '../theme';
import Checkbox from './Checkbox';
import PopupBackdrop from './PopupBackdrop';

export type SelectOption = {
  value: string;
  label: string;
  /** A second, quieter line, such as how many students a class has. */
  hint?: string;
};

type Props = {
  options: SelectOption[];
  selected: string[];
  onChange: (values: string[]) => void;
  /** Several values (checkboxes, the menu stays open) or one (picking closes it). */
  multiple?: boolean;
  label?: string;
  /** Shown in the closed box while nothing is chosen. */
  placeholder: string;
  searchPlaceholder: string;
  /** Shown in the open list when the search matches nothing. */
  noMatches: string;
  /** Accessible name of the × on a chosen value: "Remove {label}". */
  removeLabel?: (label: string) => string;
  disabled?: boolean;
};

/** Below this much room under the box, the menu opens upwards instead. */
const MENU_HEIGHT = 320;

/**
 * A dropdown with a search box, for choosing one or several of a long list.
 *
 * Closed, it shows what is chosen — as removable tags when several can be —
 * so the choice can be read and undone without opening it. Open, typing
 * narrows the list, and Enter takes the only match left.
 *
 * The menu is drawn in a `Modal` placed under the box: react-native-web gives
 * every view its own stacking context, so a menu absolutely positioned inside
 * a card would be painted over by the next card down.
 */
export default function SearchSelect({
  options,
  selected,
  onChange,
  multiple = true,
  label,
  placeholder,
  searchPlaceholder,
  noMatches,
  removeLabel,
  disabled = false,
}: Props) {
  const { palette } = useTheme();
  const window = useWindowDimensions();
  const anchor = useRef<ViewInstance>(null);
  const [frame, setFrame] = useState<{ x: number; y: number; width: number; height: number } | null>(
    null,
  );
  const [query, setQuery] = useState('');

  const chosen = useMemo(
    () => selected.map((value) => options.find((option) => option.value === value)).filter(Boolean) as SelectOption[],
    [options, selected],
  );
  const matches = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return needle
      ? options.filter(
          (option) =>
            option.label.toLowerCase().includes(needle) ||
            (option.hint ?? '').toLowerCase().includes(needle),
        )
      : options;
  }, [options, query]);

  const open = () => {
    if (disabled) return;
    setQuery('');
    anchor.current?.measureInWindow((x, y, width, height) => setFrame({ x, y, width, height }));
  };
  const close = () => setFrame(null);

  const toggle = (value: string) => {
    if (!multiple) {
      onChange([value]);
      close();
      return;
    }
    onChange(selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value]);
  };

  // Open downwards when there is room, upwards when the box sits low.
  const below = frame ? window.height - (frame.y + frame.height) : 0;
  const upwards = frame !== null && below < MENU_HEIGHT && frame.y > below;
  const menuWidth = frame ? Math.max(frame.width, Math.min(280, window.width - 2 * spacing.lg)) : 0;
  const menuLeft = frame ? Math.max(spacing.sm, Math.min(frame.x, window.width - menuWidth - spacing.sm)) : 0;

  return (
    <View style={styles.wrapper}>
      {label ? <Text style={[styles.label, { color: palette.textMuted }]}>{label}</Text> : null}
      <Pressable
        ref={anchor}
        accessibilityRole="button"
        accessibilityLabel={label ?? placeholder}
        accessibilityState={{ disabled, expanded: frame !== null }}
        disabled={disabled}
        onPress={open}
        style={({ hovered }: any) => [
          styles.box,
          {
            backgroundColor: palette.surfaceAlt,
            borderColor: frame ? palette.primary : hovered ? palette.textMuted : palette.border,
            opacity: disabled ? 0.55 : 1,
          },
        ]}
      >
        <View style={styles.values}>
          {chosen.length === 0 ? (
            <Text style={[styles.placeholder, { color: palette.textMuted }]} numberOfLines={1}>
              {placeholder}
            </Text>
          ) : multiple ? (
            chosen.map((option) => (
              <View
                key={option.value}
                style={[styles.tag, { backgroundColor: palette.primarySoft, borderColor: palette.primary }]}
              >
                <Text style={[styles.tagText, { color: palette.text }]} numberOfLines={1}>
                  {option.label}
                </Text>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={removeLabel ? removeLabel(option.label) : option.label}
                  hitSlop={6}
                  onPress={() => toggle(option.value)}
                >
                  <Text style={[styles.tagRemove, { color: palette.textMuted }]}>×</Text>
                </Pressable>
              </View>
            ))
          ) : (
            <Text style={[styles.single, { color: palette.text }]} numberOfLines={1}>
              {chosen[0].label}
            </Text>
          )}
        </View>
        <Text style={[styles.chevron, { color: palette.textMuted }]}>▾</Text>
      </Pressable>

      <Modal visible={frame !== null} transparent animationType="none" onRequestClose={close}>
        <View style={styles.backdrop}>
          {/* Before the backdrop, so the search box is the first thing in it
              that takes the focus: see PopupBackdrop. */}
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
                upwards
                  ? { bottom: window.height - frame.y + 4 }
                  : { top: frame.y + frame.height + 4 },
              ]}
            >
              <TextInput
                autoFocus
                value={query}
                onChangeText={setQuery}
                placeholder={searchPlaceholder}
                placeholderTextColor={palette.textMuted}
                accessibilityLabel={searchPlaceholder}
                onSubmitEditing={() => {
                  if (matches.length === 1) toggle(matches[0].value);
                }}
                onKeyPress={(event: any) => {
                  if (event?.nativeEvent?.key === 'Escape') close();
                }}
                style={[
                  styles.search,
                  { backgroundColor: palette.surfaceAlt, borderColor: palette.border, color: palette.text },
                ]}
              />
              <ScrollView style={styles.list} keyboardShouldPersistTaps="handled">
                {matches.length === 0 ? (
                  <Text style={[styles.empty, { color: palette.textMuted }]}>{noMatches}</Text>
                ) : (
                  matches.map((option) => {
                    const picked = selected.includes(option.value);
                    return (
                      <Pressable
                        key={option.value}
                        accessibilityRole={multiple ? 'checkbox' : 'radio'}
                        accessibilityState={multiple ? { checked: picked } : { selected: picked }}
                        onPress={() => toggle(option.value)}
                        style={({ hovered }: any) => [
                          styles.option,
                          {
                            backgroundColor: hovered
                              ? palette.surfaceAlt
                              : picked && !multiple
                                ? palette.primarySoft
                                : 'transparent',
                          },
                        ]}
                      >
                        {multiple ? <Checkbox state={picked ? 'checked' : 'unchecked'} size={18} /> : null}
                        <View style={styles.optionText}>
                          <Text style={[styles.optionLabel, { color: palette.text }]} numberOfLines={2}>
                            {option.label}
                          </Text>
                          {option.hint ? (
                            <Text style={[styles.optionHint, { color: palette.textMuted }]} numberOfLines={1}>
                              {option.hint}
                            </Text>
                          ) : null}
                        </View>
                        {!multiple && picked ? (
                          <Text style={[styles.tick, { color: palette.primary }]}>✓</Text>
                        ) : null}
                      </Pressable>
                    );
                  })
                )}
              </ScrollView>
            </View>
          ) : null}
          <PopupBackdrop onClose={close} />
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.xs },
  label: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  box: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1,
    borderRadius: radius.md,
    minHeight: 48,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  values: { flex: 1, minWidth: 0, flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  placeholder: { fontSize: 16, paddingVertical: 2 },
  single: { fontSize: 16, fontWeight: '600', paddingVertical: 2 },
  tag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: 2,
    paddingLeft: spacing.md,
    paddingRight: spacing.sm,
    maxWidth: '100%',
  },
  tagText: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
  tagRemove: { fontSize: 16, fontWeight: '800', paddingHorizontal: 2 },
  chevron: { fontSize: 14 },
  backdrop: { flex: 1 },
  menu: {
    position: 'absolute',
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.sm,
    gap: spacing.sm,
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
  search: {
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    fontSize: 15,
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  },
  list: { flexGrow: 0 },
  empty: { fontSize: 14, padding: spacing.md },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  optionText: { flex: 1, minWidth: 0 },
  optionLabel: { fontSize: 15, fontWeight: '600' },
  optionHint: { fontSize: 12 },
  tick: { fontSize: 15, fontWeight: '800' },
});
