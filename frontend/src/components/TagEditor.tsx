import React, { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { useI18n } from '../i18n';
import { KANJIBASE_TAGS, cleanTag, tagName } from '../lib/tags';
import { radius, spacing, useTheme } from '../theme';

type Props = {
  tags: string[];
  onChange: (tags: string[]) => void;
  /** Tags to offer while typing: KanjiBase's labels and the deck's own. */
  suggestions: string[];
  /** What the tags belong to, for screen readers ("一年生"). */
  of: string;
};

/**
 * A word's tags: chips with a ×, and a small box to add one. Enter (or a
 * comma) adds what was typed; while typing, matching tags already in use are
 * offered, so the same tag is not spelled two ways. KanjiBase's nine word
 * labels (godan, noun…) are always a tap away, under "KanjiBase tags".
 */
export default function TagEditor({ tags, onChange, suggestions, of }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [text, setText] = useState('');
  const [predefined, setPredefined] = useState(false);

  const add = (value: string) => {
    const tag = cleanTag(value);
    setText('');
    if (!tag || tags.includes(tag)) return;
    onChange([...tags, tag]);
  };

  const typed = cleanTag(text).toLowerCase();
  const offered = typed
    ? suggestions
        .filter((tag) => !tags.includes(tag))
        .filter((tag) => tag.toLowerCase().includes(typed) || tagName(tag, t).toLowerCase().includes(typed))
        .slice(0, 5)
    : [];

  return (
    <View style={styles.wrapper}>
      <View style={styles.row}>
        {tags.map((tag) => (
          <View key={tag} style={[styles.chip, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}>
            <Text style={[styles.chipText, { color: palette.text }]} numberOfLines={1}>
              {tagName(tag, t)}
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('tags.remove', { tag: tagName(tag, t), word: of })}
              onPress={() => onChange(tags.filter((item) => item !== tag))}
              hitSlop={6}
            >
              <Text style={[styles.remove, { color: palette.textMuted }]}>×</Text>
            </Pressable>
          </View>
        ))}
        <TextInput
          value={text}
          onChangeText={(value) => {
            // A comma ends a tag, as in a file's "tags": "a, b".
            if (value.includes(',')) {
              value.split(',').slice(0, -1).forEach(add);
              setText(value.split(',').pop() ?? '');
              return;
            }
            setText(value);
          }}
          onSubmitEditing={() => add(text)}
          blurOnSubmit={false}
          placeholder={t('tags.addPlaceholder')}
          placeholderTextColor={palette.textMuted}
          accessibilityLabel={t('tags.addTo', { word: of })}
          style={[styles.input, { color: palette.text, borderColor: palette.border }]}
        />
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ expanded: predefined }}
          accessibilityLabel={t('tags.kanjibaseFor', { word: of })}
          onPress={() => setPredefined(!predefined)}
          hitSlop={4}
          style={({ hovered }: any) => [
            styles.suggestion,
            { borderColor: hovered || predefined ? palette.primary : palette.border },
          ]}
        >
          <Text style={[styles.chipText, { color: palette.primary }]}>
            {t('tags.kanjibase')} {predefined ? '▴' : '▾'}
          </Text>
        </Pressable>
      </View>
      {predefined ? (
        <View style={styles.row}>
          {KANJIBASE_TAGS.map((tag) => {
            const on = tags.includes(tag);
            return (
              <Pressable
                key={tag}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: on }}
                onPress={() => onChange(on ? tags.filter((item) => item !== tag) : [...tags, tag])}
                style={({ hovered }: any) => [
                  styles.suggestion,
                  {
                    borderColor: on || hovered ? palette.primary : palette.border,
                    backgroundColor: on ? palette.primarySoft : 'transparent',
                  },
                ]}
              >
                <Text style={[styles.chipText, { color: on ? palette.primary : palette.text }]}>
                  {on ? '✓ ' : ''}
                  {tagName(tag, t)}
                </Text>
              </Pressable>
            );
          })}
        </View>
      ) : null}
      {offered.length ? (
        <View style={styles.row}>
          {offered.map((tag) => (
            <Pressable
              key={tag}
              accessibilityRole="button"
              onPress={() => add(tag)}
              style={({ hovered }: any) => [
                styles.suggestion,
                { borderColor: hovered ? palette.primary : palette.border, backgroundColor: palette.primarySoft },
              ]}
            >
              <Text style={[styles.chipText, { color: palette.primary }]}>+ {tagName(tag, t)}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.xs },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingLeft: spacing.sm,
    paddingRight: 6,
    paddingVertical: 2,
    maxWidth: '100%',
  },
  chipText: { fontSize: 12, fontWeight: '600', flexShrink: 1 },
  remove: { fontSize: 15, lineHeight: 16, fontWeight: '700' },
  input: {
    minWidth: 90,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
    fontSize: 12,
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  } as any,
  suggestion: { borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2 },
});
