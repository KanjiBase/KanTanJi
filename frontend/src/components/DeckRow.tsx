import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { ListedDeck } from '../hooks/useMyDecks';
import { useI18n } from '../i18n';
import { titleOf } from '../lib/languages';
import { wrappingText } from '../lib/layout';
import { spacing, useTheme } from '../theme';
import Card from './Card';
import ProgressBar from './ProgressBar';
import { Tag } from './TaskCard';

type Props = {
  deck: ListedDeck;
  tags?: string[];
  /** How much of it the learner's order has been through already. */
  behind?: string | null;
  /** Its buttons. */
  children?: React.ReactNode;
};

/** One deck in a list: what is in it, how much of it is known, and what can be done with it. */
export default function DeckRow({ deck, tags = [], behind = null, children }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const percent = deck.progress ? Math.round(deck.progress.known * 100) : null;

  return (
    <Card>
      <View style={styles.row} testID={`deck-${deck.id}`}>
        <View style={styles.about}>
          <Text style={[styles.title, { color: palette.text }]}>{titleOf(deck, meaningLanguage)}</Text>
          <View style={styles.meta}>
            {tags.map((tag) => (
              <Tag key={tag} label={tag} />
            ))}
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {t('deckEditor.counts', { kanji: deck.kanji_count, words: deck.vocab_count })}
            </Text>
          </View>
          {percent === null ? (
            <Text style={[styles.muted, { color: palette.textMuted }]}>{t('practice.notAvailableOffline')}</Text>
          ) : (
            <View style={styles.progress}>
              <View style={styles.bar}>
                <ProgressBar value={percent} total={100} />
              </View>
              <Text style={[styles.muted, { color: palette.textMuted }]}>{t('myDecks.known', { percent })}</Text>
            </View>
          )}
          {behind ? <Text style={[styles.muted, { color: palette.textMuted }]}>{behind}</Text> : null}
        </View>
        {children ? <View style={styles.actions}>{children}</View> : null}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  about: { ...wrappingText(260), gap: spacing.xs },
  title: { fontSize: 17, fontWeight: '700' },
  meta: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  progress: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, maxWidth: 420 },
  bar: { flex: 1 },
  muted: { fontSize: 14, lineHeight: 20 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
});
