import React, { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import Button from '../components/Button';
import type { useHomework } from '../components/classes/HomeworkTab';
import { StepRow } from '../components/classes/PlanOutline';
import OptionRow from '../components/OptionRow';
import TaskCard from '../components/TaskCard';
import { attemptsLeft, attemptsNote, releaseNote } from '../components/TestCards';
import { useI18n } from '../i18n';
import { isDone } from '../lib/curriculum';
import { answersOut } from '../lib/homework';
import { allowedLanguages, homeworkLanguage, homeworkWords } from '../lib/homeworkLanguage';
import { languageName } from '../lib/languages';
import { spacing } from '../theme';
import type { Assignment, WorkPart } from '../types';
import { MATERIALS, useName } from './materials';

type PartProps = {
  part: WorkPart;
  homework: Assignment;
  desk: ReturnType<typeof useHomework>;
};

const NO_NAMES = new Map<string, string>();
const NO_LESSONS = {};

function Line({ part, action, children }: { part: WorkPart; action?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <StepRow step={part} lessons={NO_LESSONS} names={NO_NAMES} action={action}>
      <View style={styles.under}>{children}</View>
    </StepRow>
  );
}

/** The button that begins an attempt; it names the part when there are several. */
function Start({ part, homework, disabled, onPress }: Pick<PartProps, 'part' | 'homework'> & { disabled?: boolean; onPress: () => void }) {
  const { t } = useI18n();
  const name = useName(part);
  const label = t(part.result?.attempts ? 'homework.retake' : 'homework.start');
  return (
    <Button
      size="sm"
      variant={isDone(part) ? 'ghost' : 'primary'}
      label={label}
      accessibilityLabel={homework.parts.length > 1 ? `${label}: ${name}` : undefined}
      disabled={disabled}
      onPress={onPress}
    />
  );
}

/** The student's best at it, and what waits to be handed in. */
function Standing({ part, desk }: Pick<PartProps, 'part' | 'desk'>) {
  const { t } = useI18n();
  const { result } = part;
  const queued = desk.queued[part.id] ?? 0;
  return (
    <>
      <TaskCard.Meta>
        {result?.attempts
          ? t('homework.yourBest', {
              score: result.best_score, max: result.max_score, percent: Math.round(result.best_pass_rate * 100),
            })
          : t('homework.notAttempted')}
      </TaskCard.Meta>
      {queued > 0 ? <TaskCard.Meta tone="primary">{t('homework.queuedAttempts', { count: queued })}</TaskCard.Meta> : null}
    </>
  );
}

/** Played on the device, in one of the languages the teacher allows. */
function ExercisePart({ part, homework, desk }: PartProps) {
  const { t, meaningLanguage } = useI18n();
  const deck = part.deck_id ? (desk.decks[part.deck_id] ?? null) : null;
  const [switchedTo, setSwitchedTo] = useState<string | null>(null);
  const languages = allowedLanguages(part.settings, deck);
  const chosen =
    switchedTo && languages.includes(switchedTo) ? switchedTo : homeworkLanguage(languages, meaningLanguage);
  const words = useMemo(
    () => (deck && chosen ? homeworkWords(deck, part.settings, chosen) : null),
    [deck, part.settings, chosen],
  );
  if (!part.deck_id) {
    return (
      <Line part={part}>
        <TaskCard.Meta tone="warning">{t('homework.deckGone')}</TaskCard.Meta>
      </Line>
    );
  }
  return (
    <Line
      part={part}
      action={
        // Nothing to ask in that language: the line below says why instead.
        words !== null && !words.canStart ? undefined : (
          <Start part={part} homework={homework} onPress={() => desk.practise(homework, part, chosen ?? undefined)} />
        )
      }
    >
      <Standing part={part} desk={desk} />
      {chosen && languages.length > 1 ? (
        <>
          <TaskCard.Meta>{t('homework.meaningsIn')}</TaskCard.Meta>
          <OptionRow<string>
            size="sm"
            selected={chosen}
            onSelect={setSwitchedTo}
            choices={languages.map((code) => ({ value: code, label: languageName(code, t) }))}
          />
        </>
      ) : null}
      {chosen && words && !words.canStart ? (
        <TaskCard.Meta tone="warning">
          {t('homework.nothingInLanguage', { language: languageName(chosen, t) })}
        </TaskCard.Meta>
      ) : chosen && words && words.missing > 0 ? (
        <TaskCard.Meta tone="warning">
          {t('homework.missingInLanguage', {
            missing: words.missing, total: words.total, language: languageName(chosen, t),
          })}
        </TaskCard.Meta>
      ) : null}
    </Line>
  );
}

/** Sat with the server, which keeps the answers, under its own limit and rule for showing them. */
function PaperPart({ part, homework, desk }: PartProps) {
  const { t, language } = useI18n();
  const name = useName(part);
  const { release } = part;
  const closed = answersOut(homework, part);
  const attempts = attemptsNote(release, t);
  const waiting = part.result?.attempts ? releaseNote(release, t, language) : null;
  const canStart = desk.isOnline && !closed && attemptsLeft(release) !== 0;
  const canReview = desk.isOnline && Boolean(part.result?.attempts) && release?.shown !== false;
  return (
    <Line
      part={part}
      action={
        <View style={styles.actions}>
          {canReview ? (
            <Button
              size="sm"
              variant="secondary"
              label={t('results.seeAnswers')}
              accessibilityLabel={homework.parts.length > 1 ? `${t('results.seeAnswers')}: ${name}` : undefined}
              onPress={() => desk.review(homework, part)}
            />
          ) : null}
          {canStart ? (
            <Start part={part} homework={homework} disabled={desk.starting} onPress={() => void desk.sit(homework, part)} />
          ) : null}
        </View>
      }
    >
      <Standing part={part} desk={desk} />
      {attempts ? <TaskCard.Meta tone="primary">{attempts}</TaskCard.Meta> : null}
      {waiting ? <TaskCard.Meta tone="primary">{waiting}</TaskCard.Meta> : null}
      {closed ? (
        <TaskCard.Meta tone="warning">{t('homework.closedForAnswers')}</TaskCard.Meta>
      ) : !desk.isOnline ? (
        <TaskCard.Meta tone="warning">{t('homework.testNeedsConnection')}</TaskCard.Meta>
      ) : null}
    </Line>
  );
}

/** What a student gets of each kind in homework; what is only looked at is as in the plan. */
const PARTS: Record<string, React.ComponentType<PartProps>> = {
  exercise: ExercisePart,
  questions: PaperPart,
  test: PaperPart,
};

export function HomeworkPart(props: PartProps) {
  const { part, desk } = props;
  const { t } = useI18n();
  if (part.is_open === false) {
    return (
      <Line part={part}>
        <TaskCard.Meta>{t('homework.partLocked')}</TaskCard.Meta>
      </Line>
    );
  }
  const Graded = PARTS[part.kind];
  if (Graded) return <Graded {...props} />;
  const { Action, Body } = MATERIALS[part.kind] ?? {};
  return (
    <Line part={part} action={Action ? <Action step={part} desk={desk.materials} /> : null}>
      {Body ? <Body step={part} desk={desk.materials} /> : null}
    </Line>
  );
}

const styles = StyleSheet.create({
  // Under the name, past the icon.
  under: { paddingLeft: spacing.sm + 18 + spacing.sm, gap: spacing.xs },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
