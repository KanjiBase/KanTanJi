import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { ListedDeck } from '../hooks/useMyDecks';
import { useI18n } from '../i18n';
import { coverageNote, titleOf } from '../lib/languages';
import { wrappingText } from '../lib/layout';
import { spacing, useTheme } from '../theme';
import Card from './Card';
import Checkbox from './Checkbox';
import ProgressBar from './ProgressBar';
import { Tag } from './TaskCard';

type Props = {
  deck: ListedDeck;
  tags?: string[];
  /** How much of it the learner's order has been through already. */
  behind?: string | null;
  onOpen?: () => void;
  /** While decks are being picked: whether this one is, and changing that. */
  picked?: boolean;
  onPick?: () => void;
  /** Its buttons. */
  children?: React.ReactNode;
};

/** One deck in a list: what is in it, how much of it is known, and what can be done with it. */
export default function DeckRow({ deck, tags = [], behind = null, onOpen, picked = false, onPick, children }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const title = titleOf(deck, meaningLanguage);
  const percent = deck.progress ? Math.round(deck.progress.known * 100) : null;
  const coverage = coverageNote(deck, meaningLanguage, t);

  return (
    <Card>
      <View style={styles.row} testID={`deck-${deck.id}`}>
        {onPick ? (
          <Pressable accessibilityRole="checkbox" accessibilityLabel={title} aria-checked={picked} hitSlop={12} onPress={onPick}>
            <Checkbox state={picked ? 'checked' : 'unchecked'} />
          </Pressable>
        ) : null}
        <View style={styles.about}>
          {onOpen ? (
            <Pressable accessibilityRole="link" accessibilityLabel={t('myDecks.open', { name: title })} onPress={onOpen}>
              <Text style={[styles.title, { color: palette.primary }]}>{title}</Text>
            </Pressable>
          ) : (
            <Text style={[styles.title, { color: palette.text }]}>{title}</Text>
          )}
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
          {coverage ? <Text style={[styles.muted, { color: palette.textMuted }]}>{coverage}</Text> : null}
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
  actions: { maxWidth: '100%', flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
});
