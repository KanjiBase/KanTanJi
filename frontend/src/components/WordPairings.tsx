import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { pairWord, type WordPairing } from '../api/words';
import { useNetwork } from '../context/NetworkContext';
import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Card from './Card';
import LinkWordDialog from './LinkWordDialog';
import Ruby from './Ruby';

type Props = {
  words: WordPairing[];
  /** Also those KanjiBase has not answered yet, which ask nothing of the learner. */
  showWaiting?: boolean;
  refresh: () => Promise<void>;
};

/** What became of the words suggested to KanjiBase, and what there is to decide. */
export default function WordPairings({ words, showWaiting = false, refresh }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isOnline } = useNetwork();
  const [linking, setLinking] = useState<WordPairing | null>(null);
  const [error, setError] = useState<string | null>(null);

  const shown = words.filter((word) => showWaiting || word.state !== 'waiting');
  if (shown.length === 0) return null;

  const meaningOf = (word: WordPairing) => word.meanings[meaningLanguage] ?? Object.values(word.meanings)[0] ?? '';

  const leave = async (word: WordPairing) => {
    setError(null);
    try {
      await pairWord(word.vocab_id, null);
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  };

  return (
    <Card>
      <View style={styles.list}>
        <Text style={[styles.title, { color: palette.text }]}>{t('linkWord.listTitle')}</Text>
        {error ? <Banner tone="error">{error}</Banner> : null}
        {shown.map((word) => (
          <View key={word.vocab_id} testID={`pairing-${word.surface}`} style={[styles.word, { borderTopColor: palette.border }]}>
            <Ruby segments={word.segments} size={22} reserveEmpty={false} />
            <View style={styles.about}>
              <Text style={[styles.meaning, { color: palette.text }]}>{meaningOf(word)}</Text>
              <Text style={[styles.state, { color: palette.textMuted }]}>
                {t(`linkWord.${word.state}`, { deck: word.deck_title })}
              </Text>
            </View>
            {word.state === 'waiting' ? null : (
              <View style={styles.actions}>
                <Button
                  size="sm"
                  label={t(word.state === 'accepted' ? 'linkWord.choose' : 'addWord.search')}
                  disabled={!isOnline}
                  onPress={() => setLinking(word)}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('linkWord.leave')}
                  disabled={!isOnline}
                  onPress={() => void leave(word)}
                />
              </View>
            )}
          </View>
        ))}
      </View>
      {linking ? (
        <LinkWordDialog
          word={{ id: linking.vocab_id, surface: linking.surface, detail: `${linking.reading} · ${meaningOf(linking)}` }}
          theirs={linking.theirs}
          onClose={() => setLinking(null)}
          onLinked={() => {
            setLinking(null);
            void refresh();
          }}
        />
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.md },
  title: { fontSize: 18, fontWeight: '700' },
  word: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
    borderTopWidth: 1,
    paddingTop: spacing.md,
  },
  about: { flexGrow: 1, flexShrink: 1, minWidth: 160 },
  meaning: { fontSize: 15, lineHeight: 22 },
  state: { fontSize: 13, lineHeight: 19 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
