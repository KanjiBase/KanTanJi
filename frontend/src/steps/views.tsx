import React from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';

import Banner from '../components/Banner';
import Button from '../components/Button';
import { HomeworkCards, type useHomework } from '../components/classes/HomeworkTab';
import { SetTestCards, type useSetTests } from '../components/classes/TestsTab';
import { useI18n } from '../i18n';
import { isDone } from '../lib/curriculum';
import { useTheme } from '../theme';
import type { Step } from '../types';
import { getKind } from './registry';

/** What a student works with from the plan. */
export type Desk = {
  practise: (step: Step) => void;
  read: (step: Step) => void;
  openFile: (step: Step) => void;
  mark: (step: Step, done: boolean) => void;
  homework: ReturnType<typeof useHomework>;
  tests: ReturnType<typeof useSetTests>;
};

export type ViewProps = { step: Step; desk: Desk; expanded: boolean; onToggle: () => void };

type StepView = {
  /** The button at the end of its line. */
  Action?: React.ComponentType<ViewProps>;
  /** What is under its line. */
  Body?: React.ComponentType<ViewProps>;
};

function useName(step: Step): string {
  const { t, meaningLanguage: language } = useI18n();
  return getKind(step.kind)?.name(step, { t, language }) ?? step.title;
}

function PractiseAction({ step, desk }: ViewProps) {
  const { t } = useI18n();
  const name = useName(step);
  // Without a total its deck is gone or has no such words.
  if (!step.available || step.total == null) return null;
  return (
    <Button
      size="sm"
      variant={isDone(step) ? 'ghost' : 'primary'}
      label={t('curriculum.practise')}
      accessibilityLabel={`${t('curriculum.practise')}: ${name}`}
      onPress={() => desk.practise(step)}
    />
  );
}

function ExerciseBody({ step }: ViewProps) {
  const { t } = useI18n();
  return step.available ? null : <Banner>{t('classes.studyUnavailable')}</Banner>;
}

function OpenAction({ step, expanded, onToggle }: ViewProps) {
  const { t } = useI18n();
  const name = useName(step);
  const label = expanded ? t('curriculum.hide') : t('steps.open');
  return (
    <Button
      size="sm"
      variant={expanded || isDone(step) ? 'ghost' : 'primary'}
      label={label}
      accessibilityLabel={`${label}: ${name}`}
      onPress={onToggle}
    />
  );
}

function HomeworkBody({ step, desk, expanded }: ViewProps) {
  const found = expanded ? desk.homework.assignments?.find((one) => one.id === step.assignment_id) : undefined;
  return found ? <HomeworkCards homework={desk.homework} items={[found]} /> : null;
}

function TestBody({ step, desk, expanded }: ViewProps) {
  const found = expanded ? desk.tests.list?.find((one) => one.id === step.test_id) : undefined;
  return found ? <SetTestCards tests={desk.tests} items={[found]} /> : null;
}

/** For what the student says themselves they are done with. */
function MarkButton({ step, desk }: ViewProps) {
  const { t } = useI18n();
  const name = useName(step);
  if (step.total == null) return null;
  const done = isDone(step);
  const label = t(done ? 'steps.unmark' : 'steps.markDone');
  return (
    <View style={styles.row}>
      <Button
        size="sm"
        variant={done ? 'ghost' : 'secondary'}
        label={label}
        accessibilityLabel={`${label}: ${name}`}
        onPress={() => desk.mark(step, !done)}
      />
    </View>
  );
}

function ReadAction({ step, desk }: ViewProps) {
  const { t } = useI18n();
  const name = useName(step);
  return (
    <Button size="sm" label={t('steps.read')} accessibilityLabel={`${t('steps.read')}: ${name}`} onPress={() => desk.read(step)} />
  );
}

function OpenFileAction({ step, desk }: ViewProps) {
  const { t } = useI18n();
  const name = useName(step);
  return (
    <Button size="sm" label={t('steps.open')} accessibilityLabel={`${t('steps.open')}: ${name}`} onPress={() => desk.openFile(step)} />
  );
}

function FileBody(props: ViewProps) {
  const { palette } = useTheme();
  const { text } = props.step.settings;
  return (
    <>
      {text ? <Text style={[styles.text, { color: palette.text }]}>{text}</Text> : null}
      <MarkButton {...props} />
    </>
  );
}

function NoteBody(props: ViewProps) {
  const { step } = props;
  const { palette } = useTheme();
  const name = useName(step);
  const { text, url } = step.settings;
  return (
    <>
      {text && text !== name ? <Text style={[styles.text, { color: palette.text }]}>{text}</Text> : null}
      {url ? (
        <Text
          accessibilityRole="link"
          onPress={() => void Linking.openURL(url)}
          style={[styles.text, styles.link, { color: palette.primary }]}
        >
          {url}
        </Text>
      ) : null}
      <MarkButton {...props} />
    </>
  );
}

/** What a student gets of each kind of step; the keys are `registry.ts`'s. */
export const VIEWS: Record<string, StepView> = {
  exercise: { Action: PractiseAction, Body: ExerciseBody },
  reading: { Action: ReadAction, Body: MarkButton },
  file: { Action: OpenFileAction, Body: FileBody },
  note: { Body: NoteBody },
  homework: { Action: OpenAction, Body: HomeworkBody },
  test: { Action: OpenAction, Body: TestBody },
};

const styles = StyleSheet.create({
  row: { flexDirection: 'row' },
  text: { fontSize: 15, lineHeight: 22 },
  link: { textDecorationLine: 'underline' },
});
