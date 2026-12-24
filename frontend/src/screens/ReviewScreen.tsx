import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Platform, StyleSheet, Text, View } from 'react-native';

import { chestName } from '../api/garden';
import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import FlashCardView from '../components/FlashCardView';
import ProgressBar from '../components/ProgressBar';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useCardSession, type CardSet } from '../hooks/useCardSession';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import type { Rating } from '../offline/fsrs';
import { spacing, useTheme } from '../theme';

const RATINGS = [
  { rating: 'again', labelKey: 'review.again' },
  { rating: 'hard', labelKey: 'review.hard' },
  { rating: 'good', labelKey: 'review.good' },
] as const satisfies readonly { rating: Rating; labelKey: string }[];

/**
 * A set of flash cards. Kept apart from `QuizScreen`, which is all score and
 * combo: here nothing is right or wrong, and stopping is as good as finishing.
 */
export default function ReviewScreen(set: CardSet) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { isAuthenticated } = useAuth();
  const { rules, streak } = useGarden();
  const session = useCardSession(set);
  const { card, position, total, rate, done } = session;
  //-- Which card is turned over, so the next one always starts on its front.
  const [turned, setTurned] = useState(-1);
  const revealed = card !== null && turned === position;

  const act = useRef({ revealed, rate, reveal: () => setTurned(position) });
  act.current = { revealed, rate, reveal: () => setTurned(position) };
  const playing = card !== null;
  useEffect(() => {
    if (Platform.OS !== 'web' || !playing) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
      const now = act.current;
      const place = ['1', '2', '3'].indexOf(event.key);
      if (now.revealed && place >= 0) now.rate(RATINGS[place].rating);
      // On a button, Space is the button's.
      else if (!now.revealed && event.key === ' ' && !(event.target as HTMLElement).closest?.('[role="button"],[role="link"],button,a')) {
        event.preventDefault();
        now.reveal();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [playing]);

  const toPractice = <Button variant="secondary" label={t('review.backToPractice')} onPress={() => navigate('decks')} />;
  const heading = [styles.heading, { color: palette.text }];
  const text = [styles.text, { color: palette.textMuted }];

  if (done && done.count > 0) {
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.message}>
            <Text accessibilityRole="header" style={heading}>{t('review.doneTitle')}</Text>
            <Text style={text}>{t('review.doneBody', { count: done.count })}</Text>
            {done.bamboo > 0 ? <BambooBadge amount={done.bamboo} size="large" signed /> : null}
            {done.completedDay ? (
              <Banner tone="success">
                {t('streak.resultTodayDone', { filled: streak.filled, days: rules.streak_days })}
              </Banner>
            ) : null}
            {done.completedDay && rules.practice_chest ? (
              <Banner tone="success">{t('quiz.chestEarnedQueued', { name: chestName(rules.practice_chest, language) })}</Banner>
            ) : null}
            {!isAuthenticated ? <Banner>{t('review.signIn')}</Banner> : null}
            <View style={styles.actions}>
              {toPractice}
              {session.hasMore ? <Button variant="ghost" label={t('today.more')} onPress={() => { setTurned(-1); session.more(); }} /> : null}
            </View>
          </View>
        </Card>
      </Screen>
    );
  }

  if (!card) {
    const loading = session.status === 'loading' || session.status === 'ready';
    return (
      <Screen centerContent>
        {loading && !done ? (
          <ActivityIndicator size="large" color={palette.primary} />
        ) : (
          <Card>
            <View style={styles.message}>
              <Text accessibilityRole="header" style={heading}>
                {t(session.status === 'error' ? 'review.failed' : 'review.emptyTitle')}
              </Text>
              {session.status === 'error' ? null : <Text style={text}>{t('review.emptyBody')}</Text>}
              <View style={styles.actions}>{toPractice}</View>
            </View>
          </Card>
        )}
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.top}>
        <Text style={text}>{t('review.position', { position: position + 1, total })}</Text>
        <Button
          size="sm"
          variant="ghost"
          label={t('review.stop')}
          // With nothing rated there is nothing to say at the end of it.
          onPress={position === 0 ? () => navigate('decks') : session.stop}
        />
      </View>
      <ProgressBar value={position} total={total} />
      <FlashCardView key={position} card={card} revealed={revealed} onDrawn={() => setTurned(position)} />
      {revealed ? (
        <View style={styles.answer}>
          <View style={styles.ratings}>
            {RATINGS.map(({ rating, labelKey }) => (
              <Button key={rating} variant="secondary" style={styles.rating} label={t(labelKey)} onPress={() => rate(rating)} />
            ))}
          </View>
          <Text style={[text, styles.centered]}>{t('review.rateHint')}</Text>
        </View>
      ) : (
        <Button label={t('review.showAnswer')} onPress={() => setTurned(position)} />
      )}
      {Platform.OS === 'web' && isWide ? <Text style={[text, styles.centered]}>{t('review.keys')}</Text> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  answer: { gap: spacing.md },
  ratings: { flexDirection: 'row', gap: spacing.sm },
  rating: { flex: 1, paddingHorizontal: spacing.sm },
  centered: { textAlign: 'center' },
  message: { alignItems: 'center', gap: spacing.lg },
  heading: { fontSize: 26, fontWeight: '800', textAlign: 'center' },
  text: { fontSize: 14, lineHeight: 20, textAlign: 'center' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.md },
});
