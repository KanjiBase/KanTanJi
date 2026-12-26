import React, { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import Button from '../components/Button';
import ClassBar from '../components/classes/ClassBar';
import CustomPracticeDialog from '../components/CustomPracticeDialog';
import FavouritesDialog from '../components/FavouritesDialog';
import HomeworkNext from '../components/HomeworkNext';
import LearningPrompt from '../components/LearningPrompt';
import PageHeader from '../components/PageHeader';
import PracticeTile from '../components/PracticeTile';
import Screen from '../components/Screen';
import TodayCard from '../components/TodayCard';
import { useStartSet } from '../hooks/useStartSet';
import { useToday } from '../hooks/useToday';
import { useI18n } from '../i18n';
import { DEFAULT_SIZE } from '../lib/today';
import { spacing } from '../theme';

/** What to study now: today's set first, other sets a tap away, and any practice at all behind a button. */
export default function PractiseScreen() {
  const { t } = useI18n();
  const practice = useToday();
  const startSet = useStartSet();
  const [open, setOpen] = useState<'custom' | 'favourites' | null>(null);
  const { today, starred, choiceOf, setChoice } = practice;

  return (
    <Screen>
      <PageHeader title={t('practice.title')} subtitle={t('practice.subtitle')} />
      <ClassBar />
      {practice.library ? (
        <LearningPrompt learning={practice.learning} decks={practice.library.decks} schedule={practice.library.schedule} />
      ) : null}
      <TodayCard practice={practice} memory />
      {today?.hasDecks ? (
        <View style={styles.tiles}>
          <PracticeTile
            testID="favourites"
            title={t('favourites.title')}
            hint={t(starred.length > 0 ? 'favourites.hint' : 'favourites.empty')}
            choice={choiceOf('favourites')}
            onChoice={(choice) => setChoice('favourites', choice)}
            canStart={starred.length === 0 ? null : today.canFavourites}
            onStart={() => startSet({ set: 'items', items: starred, size: DEFAULT_SIZE, choice: choiceOf('favourites') })}
          >
            {starred.length > 0 ? (
              <View style={styles.start}>
                <Button size="sm" variant="ghost" label={t('favourites.open', { count: starred.length })} onPress={() => setOpen('favourites')} />
              </View>
            ) : null}
          </PracticeTile>
          {today.hasTricky ? (
            <PracticeTile
              testID="tricky"
              title={t('today.tricky')}
              hint={t('today.trickyHint')}
              choice={choiceOf('tricky')}
              onChoice={(choice) => setChoice('tricky', choice)}
              canStart={today.canTricky}
              onStart={() => startSet({ set: 'tricky', choice: choiceOf('tricky') })}
            />
          ) : null}
          {today.hasNew ? (
            <PracticeTile title={t('today.learnNew')} hint={t('today.learnNewHint')} onStart={() => startSet({ set: 'new' })} />
          ) : null}
          {today.hasDraw ? (
            <PracticeTile title={t('today.draw')} hint={t('today.drawHint')} onStart={() => startSet({ set: 'draw' })} />
          ) : null}
        </View>
      ) : null}
      <HomeworkNext />
      <View style={styles.start}>
        <Button variant="secondary" label={t('practice.customOpen')} onPress={() => setOpen('custom')} />
      </View>
      <CustomPracticeDialog visible={open === 'custom'} onClose={() => setOpen(null)} />
      <FavouritesDialog visible={open === 'favourites'} onClose={() => setOpen(null)} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  start: { alignItems: 'flex-start' },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
