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
import SavedSetups from '../components/SavedSetups';
import Screen from '../components/Screen';
import TodayCard from '../components/TodayCard';
import { useSetups } from '../hooks/useSetups';
import { useStartSet } from '../hooks/useStartSet';
import { useToday } from '../hooks/useToday';
import { useI18n } from '../i18n';
import type { BundleName, SavedSetup } from '../lib/preferences';
import { spacing } from '../theme';

/** What to study now: today's set first, other sets a tap away, and any practice at all behind a button. */
export default function PractiseScreen() {
  const { t } = useI18n();
  const practice = useToday();
  const startSet = useStartSet();
  const [open, setOpen] = useState<'custom' | 'favourites' | null>(null);
  const { today, library, starred, choiceOf, setChoice, sizeOf } = practice;
  const setups = useSetups();
  const [editing, setEditing] = useState<SavedSetup | null>(null);
  /** How many a set asks, and another number. */
  const sized = (name: BundleName) => ({
    count: sizeOf(name),
    onCount: (size: number) => setChoice(name, { ...choiceOf(name), size }),
  });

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
            tone="favourites"
            title={t('favourites.title')}
            hint={t('favourites.hint')}
            emptyReason={t('favourites.empty')}
            choice={choiceOf('favourites')}
            onChoice={(choice) => setChoice('favourites', choice)}
            canStart={starred.length === 0 ? null : today.canFavourites}
            onStart={() => startSet({ set: 'items', items: starred, size: sizeOf('favourites'), choice: choiceOf('favourites') })}
            {...sized('favourites')}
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
              tone="tricky"
              title={t('today.tricky')}
              hint={t('today.trickyHint')}
              choice={choiceOf('tricky')}
              onChoice={(choice) => setChoice('tricky', choice)}
              canStart={today.canTricky}
              onStart={() => startSet({ set: 'tricky', size: sizeOf('tricky'), choice: choiceOf('tricky') })}
              {...sized('tricky')}
            />
          ) : null}
          {today.hasNew ? (
            <PracticeTile tone="new" title={t('today.learnNew')} hint={t('today.learnNewHint')} onStart={() => startSet({ set: 'new', size: sizeOf('new') })} {...sized('new')} />
          ) : null}
          {today.hasDraw ? (
            <PracticeTile tone="draw" title={t('today.draw')} hint={t('today.drawHint')} onStart={() => startSet({ set: 'draw', size: sizeOf('draw') })} {...sized('draw')} />
          ) : null}
        </View>
      ) : null}
      {library ? <SavedSetups setups={setups} library={library} onEdit={setEditing} /> : null}
      <HomeworkNext />
      <View style={styles.start}>
        <Button variant="secondary" label={t('practice.customOpen')} onPress={() => setOpen('custom')} />
      </View>
      <CustomPracticeDialog
        key={editing?.id ?? 'custom'}
        visible={open === 'custom' || editing !== null}
        editing={editing ?? undefined}
        onClose={() => {
          setOpen(null);
          setEditing(null);
        }}
      />
      <FavouritesDialog visible={open === 'favourites'} onClose={() => setOpen(null)} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  start: { alignItems: 'flex-start' },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
