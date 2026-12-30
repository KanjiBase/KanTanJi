import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { useNavigation } from '../../navigation/NavigationContext';
import { spacing, useTheme } from '../../theme';
import Button from '../Button';
import OptionRow from '../OptionRow';
import HomeworkTab from './HomeworkTab';
import StatusFilter, { type Status } from './StatusFilter';
import TestsTab from './TestsTab';

type Kind = 'all' | 'homework' | 'tests';

type Props = {
  /** Only this class's; null is every class. */
  classroomId: string | null;
  /** Some of it is the user's to set. */
  runs: boolean;
  /** Some of it is set for the user. */
  attends: boolean;
};

/** Homework and tests together: what there is to do, or how a class did. */
export default function WorkTab({ classroomId, runs, attends }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isOnline } = useNetwork();
  const [kind, setKind] = useState<Kind>('all');
  const [status, setStatus] = useState<Status>('all');
  const from = classroomId ? { classroomId } : undefined;
  const heading = (text: string) =>
    kind === 'all' ? <Text style={[styles.heading, { color: palette.text }]}>{text}</Text> : null;

  return (
    <>
      <View style={styles.bar}>
        <View style={styles.filters}>
          <OptionRow<Kind>
            size="sm"
            selected={kind}
            onSelect={setKind}
            choices={[
              { value: 'all', label: t('homework.statusAll') },
              { value: 'homework', label: t('homework.tabHomework') },
              { value: 'tests', label: t('homework.tabTests') },
            ]}
          />
          <StatusFilter
            selected={status}
            onSelect={setStatus}
            todoLabel={attends ? t('homework.statusTodo') : t('homework.statusTodoTeacher')}
            doneLabel={
              attends || kind === 'all'
                ? t('homework.statusDone')
                : t(kind === 'homework' ? 'homework.statusDoneTeacher' : 'homework.statusSatTeacher')
            }
          />
        </View>
        {runs ? (
          <View style={styles.actions}>
            <Button
              size="sm"
              label={t('homework.new')}
              disabled={!isOnline}
              onPress={() => navigate('homeworkEditor', from)}
            />
            <Button
              size="sm"
              variant="secondary"
              label={t('tests.new')}
              disabled={!isOnline}
              onPress={() => navigate('testEditor', from)}
            />
          </View>
        ) : null}
      </View>

      {kind !== 'tests' ? (
        <>
          {heading(t('homework.tabHomework'))}
          <HomeworkTab classroomId={classroomId} status={status} />
        </>
      ) : null}
      {kind !== 'homework' ? (
        <>
          {heading(t('homework.tabTests'))}
          <TestsTab written={runs} set={attends} classroomId={classroomId} status={status} />
        </>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  filters: { flexShrink: 1, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: spacing.xl, rowGap: spacing.sm },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  heading: { fontSize: 18, fontWeight: '700' },
});
