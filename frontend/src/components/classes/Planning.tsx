import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { listDecks } from '../../api/decks';
import * as filesApi from '../../api/files';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { moved, nextUnit } from '../../lib/curriculum';
import { pickFile } from '../../lib/filePicker';
import { HANDOUT_TYPES } from '../../lib/files';
import { teachable } from '../../lib/focus';
import { deviceTimeZone } from '../../lib/when';
import { useNavigation } from '../../navigation/NavigationContext';
import type { StepDraft } from '../../steps/base';
import type { Work } from '../../steps/editors';
import { getKind, STEP_KINDS } from '../../steps/registry';
import { radius, spacing, useTheme } from '../../theme';
import { assignmentClasses, type ClassFile, type ClassUnit, type Curriculum, type DeckMeta, type Step } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import ConfirmDialog from '../ConfirmDialog';
import Dialog from '../Dialog';
import SearchSelect from '../SearchSelect';
import StepIcon from '../StepIcon';
import BuildPlan from './BuildPlan';
import type { PlanViewProps } from './CurriculumTab';
import { stepNames, StepRow, UnitSection } from './PlanOutline';
import SharedDecks from './SharedDecks';
import StepEditor from './StepEditor';
import UnitEditor from './UnitEditor';

/** What is being written, of which there is one at a time: a unit or a step by its id, a new one, or many units. */
type Editing =
  | { what: 'unit' | 'step'; id: string }
  | { what: 'newUnit' | 'build' }
  | { what: 'newStep'; unitId: string; kind: string | null };

type Props = PlanViewProps & {
  unplanned: string[];
  onPlan: (curriculum: Curriculum) => void;
  onChanged: () => Promise<void>;
};

/** The plan as its teacher sees it, changed line by line in place. */
export default function Planning({ room, units, unplanned, lessons, expansion, onPlan, onChanged }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage: language } = useI18n();
  const { isOnline } = useNetwork();
  const { navigate, confirmLeave } = useNavigation();
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [work, setWork] = useState<Work[]>([]);
  const [files, setFiles] = useState<ClassFile[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [menu, setMenu] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<ClassUnit | Step | null>(null);
  const [openingAll, setOpeningAll] = useState(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [deckList, homework, tests, handouts] = await Promise.all([
          listDecks(signal),
          teaching.listAssignments(undefined, signal),
          teaching.listTests(signal),
          filesApi.listFiles(room.id, signal),
        ]);
        if (signal?.aborted) return;
        setDecks(deckList);
        setFiles(handouts.files);
        setWork([
          ...homework
            .filter((item) => assignmentClasses(item).ids.includes(room.id))
            .map(({ id, title }) => ({ kind: 'homework', id, title })),
          ...tests
            .filter((test) => test.classroom_ids.includes(room.id))
            .map(({ id, title }) => ({ kind: 'test', id, title })),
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
    setMenu(null);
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
  const edit = (next: Editing | null) =>
    confirmLeave(() => {
      setError(null);
      setNotice(null);
      setMenu(null);
      setEditing(next);
    });

  const upload = async (): Promise<ClassFile | null> => {
    const file = await pickFile(HANDOUT_TYPES);
    if (!file) return null;
    setError(null);
    setBusy(true);
    try {
      const added = await filesApi.uploadFile(room.id, file);
      setFiles((current) => [...current, added]);
      return added;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      return null;
    } finally {
      setBusy(false);
    }
  };

  const locked = !isOnline || busy;
  const saved = t('curriculum.saved');
  const studied = new Set(units.flatMap((unit) => unit.items.flatMap((step) => step.deck_id ?? [])));
  const offered = teachable(decks);
  const placed = new Set(units.flatMap((unit) => unit.items.flatMap((step) => step.assignment_id ?? step.test_id ?? [])));
  const loose = work.filter((one) => !placed.has(one.id));
  const write = (unitId: string) => (kind: string, id: string | null) => {
    const place = id ? {} : { classroomId: room.id, unitId };
    if (kind === 'homework') navigate('homeworkEditor', { assignmentId: id ?? undefined, ...place });
    else navigate('testEditor', { testId: id ?? undefined, ...place });
  };

  const deletedUnit = deleting && 'items' in deleting ? deleting : null;
  const holdsWork = (deletedUnit?.items ?? (deleting ? [deleting as Step] : [])).some(
    (step) => step.assignment_id || step.test_id,
  );
  const nameOf = (step: Step) => getKind(step.kind)?.name(step, { t, language, lessons }) ?? step.title;
  const deletedName = deletedUnit ? deletedUnit.title : deleting ? nameOf(deleting as Step) : '';
  // What would open without waiting for it.
  const gone = new Set(deletedUnit ? [deletedUnit.id, ...deletedUnit.items.map((step) => step.id)] : [deleting?.id]);
  const freed = units
    .flatMap((unit) => [unit, ...unit.items])
    .filter((part) => !gone.has(part.id) && part.after?.some((one) => gone.has((one.unit_id ?? one.step_id)!)))
    .map((part) => ('items' in part ? part.title : nameOf(part)));
  const freedNote = freed.length > 0 ? ` ${t('unlock.freed', { what: freed.join(', ') })}` : '';
  const remove = (choice?: 'keep' | 'delete') => {
    const { id } = deleting!;
    setDeleting(null);
    void run(
      () => (deletedUnit ? teaching.deleteUnit(room.id, id, choice) : teaching.deleteStep(room.id, id, choice)),
      t('curriculum.deleted', { title: deletedName }),
    );
  };

  const small = (label: string, onPress: () => void, disabled = false, named?: string) => (
    <Button
      key={label}
      size="sm"
      variant="ghost"
      label={label}
      accessibilityLabel={named}
      disabled={locked || disabled}
      onPress={onPress}
    />
  );
  const unitMenu = (unit: ClassUnit, index: number) => (
    <View style={styles.row}>
      {small(t('common.edit'), () => edit({ what: 'unit', id: unit.id }))}
      {([-1, 1] as const).map((by) =>
        small(
          t(by < 0 ? 'plan.up' : 'plan.down'),
          () => void run(() => teaching.reorderUnits(room.id, moved(units, index, by).map((one) => one.id))),
          index + by < 0 || index + by >= units.length,
        ),
      )}
      {unit.opening === 'at' && !unit.is_open
        ? ([-7, 7] as const).map((days) =>
            small(
              t(days > 0 ? 'curriculum.weekLater' : 'curriculum.weekEarlier'),
              () =>
                void run(
                  () => teaching.moveUnits(room.id, unit.id, days, deviceTimeZone()),
                  t('curriculum.movedLater'),
                ),
              false,
              t(days > 0 ? 'curriculum.weekLaterNamed' : 'curriculum.weekEarlierNamed', { title: unit.title }),
            ),
          )
        : null}
      {small(t('common.delete'), () => setDeleting(unit), false, `${t('common.delete')}: ${unit.title}`)}
    </View>
  );
  const stepMenu = (unit: ClassUnit, step: Step, index: number) => (
    <View style={styles.row}>
      {([-1, 1] as const).map((by) =>
        small(
          t(by < 0 ? 'plan.up' : 'plan.down'),
          () => void run(() => teaching.placeStep(room.id, step.id, unit.id, index + by)),
          index + by < 0 || index + by >= unit.items.length,
        ),
      )}
      {small(t('plan.duplicate'), () => void run(() => teaching.duplicateStep(room.id, step.id)))}
      {small(t('common.delete'), () => setDeleting(step), false, `${t('common.delete')}: ${nameOf(step)}`)}
      {units.length > 1 ? (
        <View style={styles.select}>
          <SearchSelect
            multiple={false}
            options={units.filter((one) => one.id !== unit.id).map((one) => ({ value: one.id, label: one.title }))}
            selected={[]}
            onChange={([id]) => {
              const target = units.find((one) => one.id === id);
              if (target) void run(() => teaching.placeStep(room.id, step.id, target.id, target.items.length));
            }}
            placeholder={t('plan.moveTo')}
            searchPlaceholder={t('plan.searchUnits')}
            noMatches={t('select.noMatches')}
            disabled={locked}
          />
        </View>
      ) : null}
    </View>
  );

  const unitEditor = (unit: ClassUnit | null) => (
    <UnitEditor
      key={unit?.id ?? 'new'}
      room={room}
      unit={unit}
      units={units}
      unplanned={unplanned}
      lessons={lessons}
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
  const stepEditor = (unit: ClassUnit, step: Step | null, key: string) => {
    const kind = getKind(key);
    if (!kind) return null;
    // A new exercise is on what the unit is about.
    const start: Partial<StepDraft> = {
      deck_id: room.ordering?.deck_id ?? unit.items.find((one) => one.deck_id)?.deck_id ?? null,
      settings: unit.characters?.length
        ? { characters: unit.characters, readable_to: unit.characters[unit.characters.length - 1] }
        : {},
    };
    return (
      <StepEditor
        key={step?.id ?? `new-${key}`}
        kind={kind}
        step={step}
        start={kind.usesDeck ? start : undefined}
        unit={unit}
        units={units}
        lessons={lessons}
        decks={offered}
        work={loose}
        files={files}
        onUpload={upload}
        busy={busy}
        onWrite={write(unit.id)}
        onCancel={() => setEditing(null)}
        onSave={(input) =>
          void run(
            () => (step ? teaching.changeStep(room.id, step.id, input) : teaching.addStep(room.id, unit.id, input)),
            saved,
          )
        }
      />
    );
  };
  const adding = (unit: ClassUnit) => {
    if (editing?.what !== 'newStep' || editing.unitId !== unit.id) {
      return small(`+ ${t('plan.addStep')}`, () => edit({ what: 'newStep', unitId: unit.id, kind: null }), false, `${t('plan.addStep')}: ${unit.title}`);
    }
    if (editing.kind) return stepEditor(unit, null, editing.kind);
    return (
      <View style={[styles.kinds, { borderColor: palette.border, backgroundColor: palette.surface }]}>
        {STEP_KINDS.map((kind) => (
          <Pressable
            key={kind.key}
            accessibilityRole="button"
            accessibilityLabel={t(kind.labelKey)}
            onPress={() => setEditing({ ...editing, kind: kind.key })}
            style={({ hovered }: any) => [styles.kind, hovered && { backgroundColor: palette.surfaceAlt }]}
          >
            <StepIcon name={kind.key} color={palette.primary} />
            <View style={styles.kindText}>
              <Text style={[styles.kindName, { color: palette.text }]}>{t(kind.labelKey)}</Text>
              <Text style={[styles.hint, { color: palette.textMuted }]}>{t(kind.hintKey)}</Text>
            </View>
          </Pressable>
        ))}
        <View style={styles.row}>{small(t('common.cancel'), () => setEditing(null))}</View>
      </View>
    );
  };

  const following = nextUnit(room, units, unplanned);
  const order = lessons[room.ordering?.deck_id ?? '']?.flatMap((lesson) => lesson.kanji);
  const names = stepNames(units, { t, language, lessons });

  return (
    <>
      {!isOnline ? <Banner>{t('classes.editNeedsConnection')}</Banner> : null}
      {units.length === 0 ? <Banner>{t('curriculum.noneTeacher')}</Banner> : null}
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      <View>
        {units.map((unit, index) => {
          const { expanded, onToggle } = expansion(unit);
          return (
            <UnitSection
              key={unit.id}
              unit={unit}
              order={order}
              names={names}
              students={room.member_count}
              expanded={expanded}
              onToggle={onToggle}
              menu={{ open: menu === unit.id, onPress: () => setMenu(menu === unit.id ? null : unit.id) }}
              under={
                editing?.what === 'unit' && editing.id === unit.id
                  ? unitEditor(unit)
                  : menu === unit.id
                    ? unitMenu(unit, index)
                    : null
              }
            >
              {[
                ...unit.items.map((step, at) => (
                  <StepRow
                    key={step.id}
                    step={step}
                    lessons={lessons}
                    names={names}
                    onPress={locked ? undefined : () => edit({ what: 'step', id: step.id })}
                    menu={{ open: menu === step.id, onPress: () => setMenu(menu === step.id ? null : step.id) }}
                  >
                    {editing?.what === 'step' && editing.id === step.id
                      ? stepEditor(unit, step, step.kind)
                      : menu === step.id
                        ? stepMenu(unit, step, at)
                        : null}
                  </StepRow>
                )),
                <View key="add" style={styles.add}>{adding(unit)}</View>,
              ]}
            </UnitSection>
          );
        })}
      </View>

      {editing?.what === 'newUnit' ? (
        unitEditor(null)
      ) : editing?.what === 'build' ? (
        <BuildPlan
          room={room}
          decks={offered}
          unplanned={unplanned}
          busy={busy}
          onCancel={() => setEditing(null)}
          onBuild={(plan) => void run(() => teaching.buildUnits(room.id, plan), saved)}
        />
      ) : (
        <View style={styles.row}>
          {following ? (
            <Button
              size="sm"
              label={t('plan.nextUnit')}
              disabled={locked}
              onPress={() => confirmLeave(() => void run(() => teaching.buildUnits(room.id, following), saved))}
            />
          ) : null}
          <Button
            size="sm"
            variant={following ? 'secondary' : 'primary'}
            label={t(following ? 'plan.emptyUnit' : 'curriculum.addUnit')}
            disabled={locked}
            onPress={() => edit({ what: 'newUnit' })}
          />
          <Button
            size="sm"
            variant="secondary"
            label={t('curriculum.build')}
            disabled={locked}
            onPress={() => edit({ what: 'build' })}
          />
          {units.some((unit) => !unit.is_open) ? (
            <Button
              size="sm"
              variant="ghost"
              label={t('curriculum.openAll')}
              disabled={locked}
              onPress={() => setOpeningAll(true)}
            />
          ) : null}
          {unplanned.length > 0 ? (
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('plan.unplanned', { count: unplanned.length })}</Text>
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
        title={t(deletedUnit ? 'curriculum.deleteTitle' : 'plan.deleteStep')}
        message={t('curriculum.deleteConfirm', { title: deletedName }) + freedNote}
        confirmLabel={t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={() => remove()}
      />
      <Dialog
        visible={deleting !== null && holdsWork}
        title={t(deletedUnit ? 'curriculum.deleteTitle' : 'plan.deleteStep')}
        subtitle={t(deletedUnit ? 'curriculum.deleteWork' : 'plan.deleteWork', { title: deletedName }) + freedNote}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button label={t('common.cancel')} variant="secondary" onPress={() => setDeleting(null)} />
            <Button
              label={t(deletedUnit ? 'curriculum.deleteKeep' : 'plan.takeOut')}
              variant="secondary"
              onPress={() => remove('keep')}
            />
            <Button
              label={t(deletedUnit ? 'curriculum.deleteAll' : 'plan.deleteForGood')}
              variant="danger"
              onPress={() => remove('delete')}
            />
          </>
        }
      />
    </>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  add: { alignItems: 'flex-start' },
  select: { minWidth: 200 },
  hint: { fontSize: 13, lineHeight: 18 },
  kinds: { width: '100%', maxWidth: 520, borderWidth: 1, borderRadius: radius.md, padding: spacing.sm, gap: 2 },
  kind: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, padding: spacing.sm, borderRadius: radius.sm },
  kindText: { flex: 1, minWidth: 0 },
  kindName: { fontSize: 15, fontWeight: '600' },
});
