import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { chestName } from '../api/garden';
import BambooBadge from '../components/Bamboo';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ProgressBar from '../components/ProgressBar';
import RateCard from '../components/RateCard';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useCardSession, type CardSet } from '../hooks/useCardSession';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';

/**
 * A set of flash cards. Kept apart from `QuizScreen`, which is all score and
 * combo: here nothing is right or wrong, and stopping is as good as finishing.
 */
export default function ReviewScreen(set: CardSet) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const { isAuthenticated } = useAuth();
  const { rules, streak } = useGarden();
  const session = useCardSession(set);
  const { card, position, total, rate, done } = session;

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
              {session.hasMore ? <Button variant="ghost" label={t('today.more')} onPress={session.more} /> : null}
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
      <RateCard key={position} card={card} onRate={rate} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  message: { alignItems: 'center', gap: spacing.lg },
  heading: { fontSize: 26, fontWeight: '800', textAlign: 'center' },
  text: { fontSize: 14, lineHeight: 20, textAlign: 'center' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.md },
});
