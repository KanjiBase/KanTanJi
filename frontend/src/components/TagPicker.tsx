import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { sortTags, TAG_GROUPS, tagGroup, tagName, type TagCount } from '../lib/tags';
import { radius, spacing, useTheme } from '../theme';
import TextField from './TextField';

type Props = {
  /**
   * The tags of the words in play (the chosen lessons and level) with how
   * many words carry each. A tag no word in play has is left out.
   */
  tags: TagCount[];
  /** The chosen tags. Empty means any word. */
  selected: string[];
  onChange: (tags: string[]) => void;
};

/** From this many tags on, a search box helps: Genki, JLPT and WaniKani alone are dozens. */
const SEARCH_FROM = 9;

/**
 * Which word tags to practise: chips with how many words carry each, grouped
 * (word type, Genki, JLPT, WaniKani, other). Within a group any chosen tag
 * will do; across groups, all of them (`matchesTags`). A chosen tag stays in
 * view even when the chosen lessons have no word with it, so it can be
 * unticked; choosing none ("Any word") is no filter at all.
 */
export default function TagPicker({ tags, selected, onChange }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [query, setQuery] = useState('');

  const toggle = (tag: string) =>
    onChange(selected.includes(tag) ? selected.filter((item) => item !== tag) : [...selected, tag]);

  // In play, plus anything chosen that no longer is (with 0).
  const all = useMemo(() => {
    const known = new Set(tags.map((item) => item.tag));
    return sortTags([...tags, ...selected.filter((tag) => !known.has(tag)).map((tag) => ({ tag, count: 0 }))]);
  }, [tags, selected]);

  const needle = query.trim().toLowerCase();
  const shown = needle
    ? all.filter(
        ({ tag }) =>
          selected.includes(tag) || tag.toLowerCase().includes(needle) || tagName(tag, t).toLowerCase().includes(needle),
      )
    : all;
  const groups = TAG_GROUPS.map((group) => ({
    group,
    items: shown.filter((item) => tagGroup(item.tag) === group),
  })).filter((entry) => entry.items.length > 0);
  // Headings only help once there is more than one kind of tag.
  const headed = new Set(all.map((item) => tagGroup(item.tag))).size > 1;

  const chip = (active: boolean, hovered: boolean) => ({
    backgroundColor: active ? palette.primarySoft : palette.surface,
    borderColor: active ? palette.primary : hovered ? palette.textMuted : palette.border,
  });

  return (
    <View style={styles.wrap}>
      {/* Kept while it holds a search, so narrowing the lessons never hides
          a filter that is still applied. */}
      {all.length >= SEARCH_FROM || query ? (
        <TextField
          value={query}
          onChangeText={setQuery}
          placeholder={t('tags.search')}
          accessibilityLabel={t('tags.search')}
          autoCapitalize="none"
        />
      ) : null}

      <View style={styles.row}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: selected.length === 0 }}
          onPress={() => onChange([])}
          style={({ hovered }: any) => [styles.chip, chip(selected.length === 0, hovered)]}
        >
          <Text style={[styles.chipText, { color: palette.text }]}>{t('tags.anyWord')}</Text>
        </Pressable>
      </View>

      {all.length === 0 ? (
        <Text style={[styles.note, { color: palette.textMuted }]}>{t('tags.noneHere')}</Text>
      ) : null}
      {needle && groups.length === 0 ? (
        <Text style={[styles.note, { color: palette.textMuted }]}>{t('tags.noMatch', { query: query.trim() })}</Text>
      ) : null}

      {groups.map(({ group, items }) => (
        <View key={group} style={styles.group}>
          {headed ? (
            <Text style={[styles.heading, { color: palette.textMuted }]}>{t(`tags.group.${group}`)}</Text>
          ) : null}
          <View style={styles.row}>
            {items.map(({ tag, count }) => {
              const active = selected.includes(tag);
              const name = tagName(tag, t);
              return (
                <Pressable
                  key={tag}
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: active }}
                  accessibilityLabel={`${name}, ${t('tags.wordCount', { count })}`}
                  onPress={() => toggle(tag)}
                  style={({ hovered }: any) => [styles.chip, chip(active, hovered), count === 0 && styles.empty]}
                >
                  <Text style={[styles.chipText, { color: palette.text }]}>
                    {name}
                    <Text style={{ color: palette.textMuted, fontWeight: '500' }}> · {count}</Text>
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.md },
  group: { gap: spacing.xs },
  heading: { fontSize: 12, fontWeight: '700', letterSpacing: 0.3, textTransform: 'uppercase' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs + 2,
    paddingHorizontal: spacing.md,
    maxWidth: '100%',
  },
  empty: { opacity: 0.6 },
  chipText: { fontSize: 14, fontWeight: '600' },
  note: { fontSize: 13 },
});
