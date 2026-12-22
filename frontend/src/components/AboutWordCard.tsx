import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import type { AboutWord } from '../types';
import Card from './Card';
import Ruby from './Ruby';

/** KanjiBase's notes and example sentences for a word that has been answered. */
export default function AboutWordCard({ about }: { about: AboutWord }) {
  const { palette } = useTheme();
  const { t } = useI18n();

  return (
    <Card>
      <View style={styles.block}>
        {about.notes.map((note, index) => (
          <Text key={index} style={[styles.text, { color: palette.text }]}>
            {note.label ? <Text style={{ color: palette.textMuted }}>{`${note.label}: `}</Text> : null}
            {note.text}
          </Text>
        ))}
        {about.examples.length > 0 ? (
          <Text style={[styles.heading, { color: palette.textMuted }]}>{t('quiz.examples')}</Text>
        ) : null}
        {about.examples.map((example, index) => (
          <View key={index} style={styles.example}>
            <Ruby segments={example.segments} size={20} reserveEmpty={false} />
            <Text style={[styles.text, { color: palette.textMuted }]}>{example.translation}</Text>
          </View>
        ))}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.sm },
  heading: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  text: { fontSize: 14, lineHeight: 20 },
  example: { alignItems: 'flex-start', gap: 2 },
});
