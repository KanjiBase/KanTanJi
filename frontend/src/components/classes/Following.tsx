import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { openFile as openClassFile } from '../../api/files';
import { useSync } from '../../context/SyncContext';
import { DEFAULT_MODE, getExercise, optionsFor } from '../../exercises/registry';
import { usePreference } from '../../hooks/usePreference';
import { useI18n } from '../../i18n';
import { MARK_OP } from '../../lib/curriculum';
import { useNavigation } from '../../navigation/NavigationContext';
import { enqueue } from '../../offline/outbox';
import { VIEWS, type Desk } from '../../steps/views';
import { spacing, useTheme } from '../../theme';
import { assignmentClasses, isOwnHomework, type Step } from '../../types';
import { isAssignmentDone } from '../AssignmentCard';
import Banner from '../Banner';
import type { PlanViewProps } from './CurriculumTab';
import { HomeworkCards, useHomework } from './HomeworkTab';
import { stepNames, StepRow, UnitSection } from './PlanOutline';
import { isSetTestDone, SetTestCards, useSetTests } from './TestsTab';

/** The plan as a student sees it: everything that has opened can be started right here. */
export default function Following({ room, units, lessons, expansion }: PlanViewProps) {
  const { palette } = useTheme();
  const { t, meaningLanguage: language } = useI18n();
  const { navigate } = useNavigation();
  const homework = useHomework();
  const tests = useSetTests();
  const { requestSync } = useSync();
  const [opened, setOpened] = useState<string | null>(null);
  // The exercise picked last for this class on the Practise page.
  const [practice] = usePreference(`practice:${room.id}`);

  const practise = (step: Step) => {
    const { settings } = step;
    const picked = getExercise(settings.mode ?? practice?.mode ?? DEFAULT_MODE);
    const exercise = picked?.offline ? picked : getExercise(DEFAULT_MODE)!;
    navigate('quiz', {
      deckId: step.deck_id!,
      mode: exercise.key,
      questionCount: settings.question_count ?? undefined,
      lessonKeys: settings.lesson_keys ?? undefined,
      maxLevel: settings.max_level ?? undefined,
      labels: settings.labels ?? undefined,
      words: {
        characters: settings.characters, readableTo: settings.readable_to, wordIds: settings.word_ids,
        // What is still to get right comes before what is only repeated.
        first: step.left,
      },
      options: optionsFor(exercise, (settings.mode ? settings.options : practice?.options) ?? {}),
    });
  };
  const [error, setError] = useState<string | null>(null);
  const openFile = (step: Step) => {
    setError(null);
    if (step.file) {
      openClassFile(step.file.id).catch((err) =>
        setError(err instanceof ApiError ? err.message : t('common.unknownError')),
      );
    }
  };
  const mark = (step: Step, done: boolean) =>
    void enqueue(MARK_OP, { step_id: step.id, done }).then(requestSync);
  const read = ({ title, settings }: Step) =>
    navigate('reader', { title: title || t('steps.reading'), text: settings.text ?? '' });
  const desk: Desk = { practise, read, openFile, mark, homework, tests };

  // What was set without a unit is still to be done.
  const placed = new Set(units.flatMap((unit) => unit.items.flatMap((step) => step.assignment_id ?? step.test_id ?? [])));
  const looseHomework = (homework.assignments ?? []).filter(
    (item) =>
      assignmentClasses(item).ids.includes(room.id) &&
      !placed.has(item.id) &&
      !isAssignmentDone(item, isOwnHomework(item)),
  );
  const looseTests = (tests.list ?? []).filter(
    (test) => test.classroom_ids.includes(room.id) && !placed.has(test.id) && isSetTestDone(test) === false,
  );

  const order = lessons[room.ordering?.deck_id ?? '']?.flatMap((lesson) => lesson.kanji);
  const names = stepNames(units, { t, language, lessons });

  return (
    <>
      {homework.error ? <Banner tone="error">{homework.error}</Banner> : null}
      {tests.error ? <Banner tone="error">{tests.error}</Banner> : null}
      {error ? <Banner tone="error">{error}</Banner> : null}
      {units.length === 0 ? <Banner>{t('curriculum.none')}</Banner> : null}
      <View>
        {units.map((unit) => (
          <UnitSection key={unit.id} unit={unit} order={order} names={names} {...expansion(unit)}>
            {unit.items.map((step) => {
              const { Action, Body } = VIEWS[step.kind] ?? {};
              const props = {
                step, desk, expanded: opened === step.id,
                onToggle: () => setOpened((now) => (now === step.id ? null : step.id)),
              };
              return (
                <StepRow key={step.id} step={step} lessons={lessons} names={names} action={Action ? <Action {...props} /> : null}>
                  {Body && step.is_open !== false ? (
                    <View style={styles.body}>
                      <Body {...props} />
                    </View>
                  ) : null}
                </StepRow>
              );
            })}
          </UnitSection>
        ))}
      </View>
      {looseHomework.length + looseTests.length > 0 ? (
        <View style={styles.section}>
          <Text style={[styles.title, { color: palette.text }]}>{t('curriculum.besides')}</Text>
          <HomeworkCards homework={homework} items={looseHomework} />
          <SetTestCards tests={tests} items={looseTests} />
        </View>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
  title: { fontSize: 18, fontWeight: '700' },
  body: { paddingLeft: spacing.xl + spacing.md, gap: spacing.xs },
});
