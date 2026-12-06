import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import Button from './Button';
import { WIDE_CONTENT_MAX_WIDTH } from './Screen';
import TextField from './TextField';

type Props = {
  /** Room for the deck's name in the bar (a desktop); on a phone it sits at the top. */
  wide: boolean;
  title: string;
  onTitleChange: (title: string) => void;
  words: number;
  kanji: number;
  onSelectAll: () => void;
  onClear: () => void;
  /** How many lessons the deck has; the button opens them. */
  lessonCount: number;
  onLessons: () => void;
  editing: boolean;
  saving: boolean;
  onSave: () => void;
  onStartNew: () => void;
  /** What the last save said, or why it could not: shown here, where it is in view. */
  message: { tone: 'error' | 'success'; text: string } | null;
};

/**
 * The deck builder's bar, pinned below the page: what is picked so far and
 * the buttons to save it. A course can be hundreds of kanji long, so the
 * count and Save stay in view however far down the learner is.
 */
export default function BuilderBar({
  wide,
  title,
  onTitleChange,
  words,
  kanji,
  onSelectAll,
  onClear,
  lessonCount,
  onLessons,
  editing,
  saving,
  onSave,
  onStartNew,
  message,
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  return (
    <View style={[styles.bar, { backgroundColor: palette.surface, borderTopColor: palette.border }]}>
      <View style={[styles.inner, { maxWidth: WIDE_CONTENT_MAX_WIDTH }]}>
        {message ? (
          <Text
            accessibilityLiveRegion="polite"
            style={[styles.message, { color: message.tone === 'error' ? palette.danger : palette.success }]}
          >
            {message.text}
          </Text>
        ) : null}
        <View style={[styles.row, !wide && styles.rowCompact]}>
          {wide ? (
            <View style={styles.name}>
              <TextField
                value={title}
                onChangeText={onTitleChange}
                placeholder={t('decks.deckNamePlaceholder')}
                accessibilityLabel={t('decks.deckName')}
                editable={!saving}
              />
            </View>
          ) : null}
          <View style={styles.counts}>
            <Text style={[styles.words, { color: palette.text }]}>{t('decks.wordsSelected', { count: words })}</Text>
            <Text style={[styles.kanji, { color: palette.textMuted }]}>{t('decks.acrossKanji', { count: kanji })}</Text>
          </View>
          <View style={styles.buttons}>
            <Button label={t('decks.selectAll')} variant="ghost" size="sm" onPress={onSelectAll} />
            <Button label={t('decks.clear')} variant="ghost" size="sm" onPress={onClear} disabled={words === 0} />
            <Button
              label={lessonCount > 0 ? t('lessons.title', { count: lessonCount }) : t('decks.lessons')}
              variant="ghost"
              size="sm"
              onPress={onLessons}
            />
            {editing ? (
              <Button label={t('decks.startNew')} variant="ghost" size="sm" onPress={onStartNew} />
            ) : null}
            <Button
              label={editing ? t('decks.saveChanges') : t('decks.create')}
              onPress={onSave}
              loading={saving}
              disabled={words === 0}
            />
          </View>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    borderTopWidth: 1,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  inner: { width: '100%', gap: spacing.sm },
  message: { fontSize: 14, fontWeight: '600' },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  rowCompact: { gap: spacing.sm },
  name: { flexGrow: 1, flexBasis: 220, maxWidth: 360 },
  counts: { flexGrow: 1, minWidth: 110 },
  words: { fontSize: 17, fontWeight: '700' },
  kanji: { fontSize: 12 },
  // No wider than the bar, so on a phone the buttons wrap onto a second line
  // instead of running off the screen.
  buttons: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.xs,
    flexShrink: 1,
    maxWidth: '100%',
  },
});
