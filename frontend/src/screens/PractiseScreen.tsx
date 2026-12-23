import React, { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import Button from '../components/Button';
import ClassBar from '../components/classes/ClassBar';
import CustomPracticeDialog from '../components/CustomPracticeDialog';
import HomeworkNext from '../components/HomeworkNext';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import TodayCard from '../components/TodayCard';
import { useI18n } from '../i18n';

/** What to study now: today's cards first, and any other practice a tap away. */
export default function PractiseScreen() {
  const { t } = useI18n();
  const [customOpen, setCustomOpen] = useState(false);

  return (
    <Screen>
      <PageHeader title={t('practice.title')} subtitle={t('practice.subtitle')} />
      <ClassBar />
      <TodayCard sets />
      <HomeworkNext />
      <View style={styles.custom}>
        <Button variant="secondary" label={t('practice.customOpen')} onPress={() => setCustomOpen(true)} />
      </View>
      <CustomPracticeDialog visible={customOpen} onClose={() => setCustomOpen(false)} />
    </Screen>
  );
}

const styles = StyleSheet.create({ custom: { alignItems: 'flex-start' } });
