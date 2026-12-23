import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { listDecks } from '../../api/decks';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { DEFAULT_MODE, getExercise, optionsFor } from '../../exercises/registry';
import { useDeckLessons } from '../../hooks/useDeckLessons';
import { usePreference } from '../../hooks/usePreference';
import { useI18n } from '../../i18n';
import { moved } from '../../lib/curriculum';
import { deviceTimeZone } from '../../lib/when';
import { useNavigation } from '../../navigation/NavigationContext';
import { cachedCurriculum } from '../../offline/cache';
import { spacing, useTheme } from '../../theme';
import {
  assignmentClasses,
  isOwnHomework,
  type ClassUnit,
  type Classroom,
  type Curriculum,
  type DeckMeta,
  type UnitItem,
} from '../../types';
import { isAssignmentDone } from '../AssignmentCard';
import Banner from '../Banner';
import Button from '../Button';
import ConfirmDialog from '../ConfirmDialog';
import Dialog from '../Dialog';
import BuildFromCourse from './BuildFromCourse';
import { HomeworkCards, useHomework } from './HomeworkTab';
import SharedDecks from './SharedDecks';
import { isSetTestDone, SetTestCards, useSetTests } from './TestsTab';
import UnitCard from './UnitCard';
import UnitEditor, { type Work } from './UnitEditor';

type Props = {
  room: Classroom;
  /** Whether it is yours to change. */
  teacher: boolean;
  /** Something about the class changed on the server. */
  onChanged: () => Promise<void>;
};

/**
 * What the class goes through and when: its units in order, each opening by
 * itself. A student works from here; the unit the class is at is open on the
 * page, the others can be looked into once they have opened.
 */
export default function CurriculumTab({ room, teacher, onChanged }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const { version } = useSync();
  const [curriculum, setCurriculum] = useState<Curriculum | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void cachedCurriculum(room.id).then((saved) => {
      if (!cancelled && saved) setCurriculum((current) => current ?? saved);
    });
    return () => {
      cancelled = true;
    };
  }, [room.id]);
  // Read again with the class itself, which is when a unit has opened too.
  const reading = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    reading.current = controller;
    teaching
      .fetchCurriculum(room.id, controller.signal)
      .then((fresh) => {
        if (controller.signal.aborted) return;
        setCurriculum(fresh);
        setError(null);
      })
      .catch((err) => {
        if (controller.signal.aborted || err?.name === 'AbortError') return;
        if (err instanceof ApiError && err.isNetworkError) return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      });
    return () => controller.abort();
  }, [room, version, t]);

  // A read still on its way is from before the change.
  const changed = (next: Curriculum) => {
    reading.current?.abort();
    setCurriculum(next);
  };

  // The unit the class is at is open until closed, others once opened.
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  const expansion = (unit: ClassUnit) => ({
    expanded: toggled[unit.id] ?? unit.is_current,
    onToggle: () => setToggled((all) => ({ ...all, [unit.id]: !(all[unit.id] ?? unit.is_current) })),
  });
  const units = curriculum?.units ?? [];
  const { lessons } = useDeckLessons(units.flatMap((unit) => unit.items.flatMap((item) => item.deck_id ?? [])));

  return (
    <>
      {error ? <Banner tone="error">{error}</Banner> : null}
      {curriculum === null ? (
        !isOnline ? (
          <Banner>{t('classes.needsConnection')}</Banner>
        ) : error ? null : (
          <ActivityIndicator color={palette.primary} />
        )
      ) : teacher ? (
        <Planning room={room} units={units} lessons={lessons} expansion={expansion} onPlan={changed} onChanged={onChanged} />
      ) : (
        <Following room={room} units={units} lessons={lessons} expansion={expansion} />
      )}
    </>
  );
}

type ViewProps = {
  room: Classroom;
  units: ClassUnit[];
  lessons: ReturnType<typeof useDeckLessons>['lessons'];
  expansion: (unit: ClassUnit) => { expanded: boolean; onToggle: () => void };
};

/** A student's: everything that has opened can be started right here. */
function Following({ room, units, lessons, expansion }: ViewProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const homework = useHomework();
  const tests = useSetTests();
  // The exercise picked last for this class on the Practise page.
  const [practice] = usePreference(`practice:${room.id}`);

  const practise = (deckId: string, lessonKeys: string[]) => {
    const picked = practice?.mode ? getExercise(practice.mode) : undefined;
    const exercise = picked?.offline ? picked : getExercise(DEFAULT_MODE)!;
    navigate('quiz', {
      deckId,
      mode: exercise.key,
      lessonKeys: lessonKeys.length > 0 ? lessonKeys : undefined,
      options: optionsFor(exercise, practice?.options ?? {}),
    });
  };
  const renderWork = (item: UnitItem) => {
    if (item.kind === 'homework') {
      const found = homework.assignments?.find((one) => one.id === item.assignment_id);
      return found ? <HomeworkCards homework={homework} items={[found]} /> : null;
    }
    const found = tests.list?.find((one) => one.id === item.test_id);
    return found ? <SetTestCards tests={tests} items={[found]} /> : null;
  };

  // What was set without a unit is still to be done.
  const placed = new Set(units.flatMap((unit) => unit.items.flatMap((item) => item.assignment_id ?? item.test_id ?? [])));
  const looseHomework = (homework.assignments ?? []).filter(
    (item) =>
      assignmentClasses(item).ids.includes(room.id) &&
      !placed.has(item.id) &&
      !isAssignmentDone(item, isOwnHomework(item)),
  );
  const looseTests = (tests.list ?? []).filter(
    (test) => test.classroom_ids.includes(room.id) && !placed.has(test.id) && isSetTestDone(test) === false,
  );

  return (
    <>
      {homework.error ? <Banner tone="error">{homework.error}</Banner> : null}
      {tests.error ? <Banner tone="error">{tests.error}</Banner> : null}
      {units.length === 0 ? <Banner>{t('curriculum.none')}</Banner> : null}
      {units.map((unit) => (
        <UnitCard
          key={unit.id}
          unit={unit}
          lessons={lessons}
          {...expansion(unit)}
          onPractise={practise}
          renderWork={renderWork}
        />
      ))}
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

/** Its teacher's: the plan, and changing it. */
function Planning({
  room,
  units,
  lessons,
  expansion,
  onPlan,
  onChanged,
}: ViewProps & { onPlan: (curriculum: Curriculum) => void; onChanged: () => Promise<void> }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const { navigate, confirmLeave } = useNavigation();
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [work, setWork] = useState<Work[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  //-- What is being written: a unit by its id, a new one, or units from a course.
  const [editing, setEditing] = useState<string | 'new' | 'build' | null>(null);
  const [deleting, setDeleting] = useState<ClassUnit | null>(null);
  const [openingAll, setOpeningAll] = useState(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [deckList, homework, tests] = await Promise.all([
          listDecks(signal),
          teaching.listAssignments(undefined, signal),
          teaching.listTests(signal),
        ]);
        if (signal?.aborted) return;
        setDecks(deckList);
        setWork([
          ...homework
            .filter((item) => assignmentClasses(item).ids.includes(room.id))
            .map(({ id, title, due_at }) => ({ kind: 'homework' as const, id, title, due_at })),
          ...tests
            .filter((test) => test.classroom_ids.includes(room.id))
            .map(({ id, title, due_at }) => ({ kind: 'test' as const, id, title, due_at: due_at ?? null })),
        ]);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        if (err instanceof ApiError && err.isNetworkError) return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [room.id, t],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const run = async (action: () => Promise<Curriculum | unknown>, done?: string) => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const answer = await action();
      if (answer && typeof answer === 'object' && 'units' in answer) onPlan(answer as Curriculum);
      setEditing(null);
      if (done) setNotice(done);
      await Promise.all([onChanged(), load()]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const edit = (what: typeof editing) =>
    confirmLeave(() => {
      setError(null);
      setNotice(null);
      setEditing(what);
    });

  // What a class may study: courses and the teacher's own decks (the server checks).
  const teachable = decks.filter((deck) => deck.kind === 'library' || deck.is_owner);
  const studied = new Set(units.flatMap((unit) => unit.items.flatMap((item) => item.deck_id ?? [])));
  const holdsWork = (deleting?.items ?? []).some((item) => item.assignment_id || item.test_id);
  const locked = !isOnline || busy;
  const saved = t('curriculum.saved');

  const remove = (choice?: 'keep' | 'delete') => {
    const unit = deleting!;
    setDeleting(null);
    void run(() => teaching.deleteUnit(room.id, unit.id, choice), t('curriculum.deleted', { title: unit.title }));
  };
  const move = (unit: ClassUnit, days: number) =>
    void run(() => teaching.moveUnits(room.id, unit.id, days, deviceTimeZone()), t('curriculum.movedLater'));
  const editor = (unit: ClassUnit | null) => (
    <UnitEditor
      key={unit?.id ?? 'new'}
      unit={unit}
      decks={teachable}
      work={work}
      busy={busy}
      onCancel={() => setEditing(null)}
      onSave={(input) =>
        void run(
          () => (unit ? teaching.updateUnit(room.id, unit.id, input) : teaching.addUnit(room.id, input)),
          saved,
        )
      }
    />
  );

  return (
    <>
      {!isOnline ? <Banner>{t('classes.editNeedsConnection')}</Banner> : null}
      {units.length === 0 ? <Banner>{`${t('curriculum.noneTeacher')} ${t('curriculum.hintTeacher')}`}</Banner> : null}

      {units.map((unit, index) =>
        editing === unit.id ? (
          <React.Fragment key={unit.id}>
            {error ? <Banner tone="error">{error}</Banner> : null}
            {editor(unit)}
          </React.Fragment>
        ) : (
          <UnitCard
            key={unit.id}
            unit={unit}
            lessons={lessons}
            students={room.member_count}
            {...expansion(unit)}
            actions={
              <>
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('common.edit')}
                  accessibilityLabel={`${t('common.edit')}: ${unit.title}`}
                  disabled={locked}
                  onPress={() => edit(unit.id)}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('homework.new')}
                  accessibilityLabel={`${t('homework.new')}: ${unit.title}`}
                  disabled={locked}
                  onPress={() => navigate('homeworkEditor', { classroomId: room.id, unitId: unit.id })}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('tests.new')}
                  accessibilityLabel={`${t('tests.new')}: ${unit.title}`}
                  disabled={locked}
                  onPress={() => navigate('testEditor', { classroomId: room.id, unitId: unit.id })}
                />
                {unit.opening === 'at' && !unit.is_open
                  ? ([-7, 7] as const).map((days) => (
                      <Button
                        key={days}
                        size="sm"
                        variant="ghost"
                        label={days > 0 ? t('curriculum.weekLater') : t('curriculum.weekEarlier')}
                        accessibilityLabel={t(days > 0 ? 'curriculum.weekLaterNamed' : 'curriculum.weekEarlierNamed', {
                          title: unit.title,
                        })}
                        disabled={locked}
                        onPress={() => move(unit, days)}
                      />
                    ))
                  : null}
                {([-1, 1] as const).map((by) => (
                  <Button
                    key={by}
                    size="sm"
                    variant="ghost"
                    label={by < 0 ? '↑' : '↓'}
                    accessibilityLabel={t(by < 0 ? 'classes.moveUp' : 'classes.moveDown', { title: unit.title })}
                    disabled={locked || index + by < 0 || index + by >= units.length}
                    onPress={() =>
                      void run(() => teaching.reorderUnits(room.id, moved(units, index, by).map((one) => one.id)))
                    }
                  />
                ))}
                <Button
                  size="sm"
                  variant="ghost"
                  label={t('common.delete')}
                  accessibilityLabel={`${t('common.delete')}: ${unit.title}`}
                  disabled={locked}
                  onPress={() => setDeleting(unit)}
                />
              </>
            }
          />
        ),
      )}

      {error && !units.some((unit) => unit.id === editing) ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {editing === 'new' ? (
        editor(null)
      ) : editing === 'build' ? (
        <BuildFromCourse
          decks={teachable}
          busy={busy}
          onCancel={() => setEditing(null)}
          onBuild={(input) => void run(() => teaching.buildUnits(room.id, input), saved)}
        />
      ) : (
        <View style={styles.row}>
          <Button label={t('curriculum.addUnit')} disabled={locked} onPress={() => edit('new')} />
          <Button
            variant="secondary"
            label={t('curriculum.build')}
            disabled={locked}
            onPress={() => edit('build')}
          />
          {units.some((unit) => !unit.is_open) ? (
            <Button
              variant="secondary"
              label={t('curriculum.openAll')}
              disabled={locked}
              onPress={() => setOpeningAll(true)}
            />
          ) : null}
        </View>
      )}

      <SharedDecks
        room={room}
        decks={decks}
        studied={studied}
        editable={isOnline}
        busy={busy}
        run={(action) => confirmLeave(() => void run(action))}
      />

      <ConfirmDialog
        visible={openingAll}
        title={t('curriculum.openAll')}
        message={t('curriculum.openAllConfirm')}
        confirmLabel={t('curriculum.openAll')}
        onCancel={() => setOpeningAll(false)}
        onConfirm={() => {
          setOpeningAll(false);
          void run(() => teaching.openAllUnits(room.id), saved);
        }}
      />
      <ConfirmDialog
        visible={deleting !== null && !holdsWork}
        title={t('curriculum.deleteTitle')}
        message={t('curriculum.deleteConfirm', { title: deleting?.title ?? '' })}
        confirmLabel={t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={() => remove()}
      />
      <Dialog
        visible={deleting !== null && holdsWork}
        title={t('curriculum.deleteTitle')}
        subtitle={t('curriculum.deleteWork', { title: deleting?.title ?? '' })}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button label={t('common.cancel')} variant="secondary" onPress={() => setDeleting(null)} />
            <Button label={t('curriculum.deleteKeep')} variant="secondary" onPress={() => remove('keep')} />
            <Button label={t('curriculum.deleteAll')} variant="danger" onPress={() => remove('delete')} />
          </>
        }
      />
    </>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
  title: { fontSize: 20, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
