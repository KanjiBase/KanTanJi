import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import type { AboutWord } from '../types';
import Card from './Card';
import RichText from './RichText';
import Ruby from './Ruby';

type DetailsProps = {
  about: AboutWord;
  /** A heading over the examples, where they are not part of a card (answer feedback). */
  heading?: boolean;
  showRuby?: boolean;
};

/**
 * A word's example sentences, then its notes as an Anki card shows its fields:
 * the label as a heading, the text under it. Anything from the data may carry
 * furigana markup.
 */
export function WordDetails({ about, heading = false, showRuby = true }: DetailsProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.block}>
      {heading && about.examples.length > 0 ? (
        <Text style={[styles.heading, { color: palette.textMuted }]}>{t('quiz.examples')}</Text>
      ) : null}
      {about.examples.map((example, index) => (
        <View key={`example-${index}`} style={styles.example}>
          <Ruby segments={example.segments} size={18} weight="400" reserveEmpty={false} align="start" showRuby={showRuby} />
          <RichText text={example.translation} size={14} color={palette.textMuted} showRuby={showRuby} />
        </View>
      ))}
      {about.notes.map((note, index) => (
        <View key={`note-${index}`} style={styles.note}>
          {note.label ? <Text style={[styles.label, { color: palette.text }]}>{note.label}</Text> : null}
          <RichText text={note.text} size={15} showRuby={showRuby} />
        </View>
      ))}
    </View>
  );
}

/** KanjiBase's notes and example sentences for a word that has been answered. */
export default function AboutWordCard({ about }: { about: AboutWord }) {
  return (
    <Card>
      <WordDetails about={about} heading />
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md, alignSelf: 'stretch' },
  heading: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  example: { alignItems: 'flex-start', gap: 2 },
  note: { alignItems: 'flex-start', gap: 2 },
  label: { fontSize: 15, fontWeight: '700' },
});
