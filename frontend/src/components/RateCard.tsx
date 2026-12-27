import React, { useEffect, useRef, useState } from 'react';
import { Platform, StyleSheet, Text, View } from 'react-native';

import { FuriganaArea } from '../context/FuriganaContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import type { FlashCard } from '../offline/cards';
import type { Rating } from '../offline/fsrs';
import { spacing, useTheme } from '../theme';
import Button from './Button';
import FlashCardView from './FlashCardView';
import Screen from './Screen';
import SessionFooter from './SessionFooter';

const RATINGS = [
  { rating: 'again', labelKey: 'review.again' },
  { rating: 'hard', labelKey: 'review.hard' },
  { rating: 'good', labelKey: 'review.good' },
] as const satisfies readonly { rating: Rating; labelKey: string }[];

type Props = { card: FlashCard; onRate: (rating: Rating) => void; /** The session's bar, pinned above the card. */ bar: React.ReactNode };

/**
 * One flash card, from its front to its rating, by touch or by keys, as a whole
 * page: the card scrolls, the buttons stay pinned under it. Give it a `key` of
 * the card's place, so the next one starts on its front.
 */
export default function RateCard({ card, onRate, bar }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const [revealed, setRevealed] = useState(false);
  const reveal = () => setRevealed(true);

  const act = useRef({ revealed, onRate });
  act.current = { revealed, onRate };
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
      const now = act.current;
      const place = ['1', '2', '3'].indexOf(event.key);
      if (now.revealed && place >= 0) now.onRate(RATINGS[place].rating);
      // On a button, Space is the button's.
      else if (!now.revealed && event.key === ' ' && !(event.target as HTMLElement).closest?.('[role="button"],[role="link"],button,a')) {
        event.preventDefault();
        reveal();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const text = [styles.text, { color: palette.textMuted }];
  const footer = (
    <SessionFooter>
      {revealed ? (
        <View style={styles.ratings}>
          {RATINGS.map(({ rating, labelKey }) => (
            <Button key={rating} variant="secondary" style={styles.rating} label={t(labelKey)} onPress={() => onRate(rating)} />
          ))}
        </View>
      ) : (
        <Button label={t('review.showAnswer')} onPress={reveal} />
      )}
      {Platform.OS === 'web' && isWide ? <Text style={text}>{t('review.keys')}</Text> : null}
    </SessionFooter>
  );
  return (
    <Screen header={bar} footer={footer}>
      {/* Turning the card hides its furigana again. */}
      <FuriganaArea key={String(revealed)}>
        <FlashCardView card={card} revealed={revealed} onDrawn={reveal} />
        {revealed ? <Text style={text}>{t('review.rateHint')}</Text> : null}
      </FuriganaArea>
    </Screen>
  );
}

const styles = StyleSheet.create({
  ratings: { flexDirection: 'row', gap: spacing.sm },
  rating: { flex: 1, paddingHorizontal: spacing.sm },
  text: { fontSize: 14, lineHeight: 20, textAlign: 'center' },
});
