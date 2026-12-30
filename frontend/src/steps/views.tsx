import React from 'react';

import Banner from '../components/Banner';
import Button from '../components/Button';
import { HomeworkCards, type useHomework } from '../components/classes/HomeworkTab';
import { SetTestCards, type useSetTests } from '../components/classes/TestsTab';
import { useI18n } from '../i18n';
import { isDone } from '../lib/curriculum';
import type { Step } from '../types';
import { MATERIALS, useName, type MaterialDesk } from './materials';

/** What a student works with from the plan. */
export type Desk = MaterialDesk & {
  practise: (step: Step) => void;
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

/** What a student gets of each kind of step; the keys are `registry.ts`'s. */
export const VIEWS: Record<string, StepView> = {
  exercise: { Action: PractiseAction, Body: ExerciseBody },
  ...MATERIALS,
  homework: { Action: OpenAction, Body: HomeworkBody },
  test: { Action: OpenAction, Body: TestBody },
};
