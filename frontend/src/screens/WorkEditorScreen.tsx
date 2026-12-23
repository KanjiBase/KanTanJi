import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import * as filesApi from '../api/files';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import KindPicker from '../components/classes/KindPicker';
import { StepRow } from '../components/classes/PlanOutline';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import SearchSelect from '../components/SearchSelect';
import SittingFields from '../components/SittingFields';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useUnits } from '../hooks/useUnits';
import { useI18n, type TranslationKey } from '../i18n';
import { aboutUnit, moved } from '../lib/curriculum';
import { pickFile } from '../lib/filePicker';
import { HANDOUT_TYPES } from '../lib/files';
import { teachable } from '../lib/focus';
import { languageName } from '../lib/languages';
import { releaseProblem } from '../lib/questions';
import { badWhen, inputWhen, parseWhen } from '../lib/when';
import { asStep, duplicated, newPart, partDraft, partInput, type PartDraft } from '../lib/workParts';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import type { StepKind } from '../steps/base';
import { EDITORS } from '../steps/editors';
import { getKind } from '../steps/registry';
import { spacing, useTheme } from '../theme';
import type { ClassFile, Classroom, DeckMeta, FileOfStep, PassRule, ResultsShown, TestForTeacher } from '../types';

type Props = {
  /** Which of the two is written; what they are made of is the same. */
  work: 'homework' | 'test';
  /** Of what is there already; without it, a new one is written. */
  id?: string;
  /** A new test starts as a copy of this one. */
  templateId?: string;
  /** Arrived from a class page: start with that class chosen. */
  classroomId?: string;
  /** The unit of that class a new one goes into. */
  unitId?: string;
  /** A kind of step a new one starts with. */
  start?: string;
};

type HomeworkParams = { assignmentId?: string } & Pick<Props, 'classroomId' | 'unitId' | 'start'>;
type TestParams = { testId?: string } & Pick<Props, 'templateId' | 'classroomId' | 'unitId'>;

export const HomeworkEditorScreen = ({ assignmentId, ...rest }: HomeworkParams) => (
  <WorkEditor work="homework" id={assignmentId} {...rest} />
);
export const TestEditorScreen = ({ testId, ...rest }: TestParams) => <WorkEditor work="test" id={testId} {...rest} />;

type Form = {
  title: string;
  /** Homework calls it instructions. */
  description: string;
  classIds: string[];
  parts: PartDraft[];
  due_at: string;
  /** homework */
  passMark: string;
  pass_rule: PassRule;
  in_order: boolean;
  /** test */
  available_from: string;
  max_attempts: number | null;
  results_shown: ResultsShown;
};

const WORDS = {
  homework: {
    new: 'homework.new', edit: 'homework.edit', hint: 'homework.editorHint', title: 'homework.homeworkTitle',
    titlePlaceholder: 'homework.homeworkTitlePlaceholder', description: 'homework.instructions',
    forClasses: 'homework.forClasses', chooseClasses: 'select.chooseClasses', noClasses: 'homework.noClasses',
    needTitle: 'homework.needTitle', due: 'homework.dueDateOptional', nothing: 'homework.needParts',
  },
  test: {
    new: 'tests.new', edit: 'tests.edit', hint: 'tests.editorHint', title: 'tests.testTitle',
    titlePlaceholder: 'tests.testTitlePlaceholder', description: 'tests.descriptionLabel',
    forClasses: 'tests.forClasses', chooseClasses: 'select.chooseClassesOrTemplate', noClasses: 'tests.noClasses',
    needTitle: 'tests.needTitle', due: 'tests.dueAt', nothing: 'steps.needQuestions',
  },
} as const satisfies Record<string, Record<string, TranslationKey>>;

/**
 * Writing or changing homework or a test: who it is for, what it is made of,
 * and its rules. The parts are the same steps a unit has, changed in place;
 * nothing is saved until all of it is.
 *
 * Everything can be changed after it is set. A part that stays keeps what was
 * handed in for it, with the marks given then.
 */
function WorkEditor({ work, id, templateId, classroomId, unitId, start }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { user } = useAuth();
  const userId = user?.id;
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const homework = work === 'homework';
  const words = WORDS[work];

  const [form, setForm] = useState<Form>({
    title: '', description: '', classIds: classroomId ? [classroomId] : [], parts: [], due_at: '',
    passMark: '60', pass_rule: 'each', in_order: false,
    // Shown on closing unless the teacher picks otherwise: that needs a
    // deadline, and the form says so rather than let the answers never come out.
    available_from: '', max_attempts: null, results_shown: 'on_close',
  });
  const set = (fields: Partial<Form>) => setForm((current) => ({ ...current, ...fields }));
  const setParts = (change: (parts: PartDraft[]) => PartDraft[]) =>
    setForm((current) => ({ ...current, parts: change(current.parts) }));

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [classrooms, setClassrooms] = useState<Classroom[]>([]);
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [tests, setTests] = useState<TestForTeacher[]>([]);
  const [files, setFiles] = useState<Record<string, ClassFile[]>>({});
  /** The files of parts it had, whatever classes are chosen now. */
  const [ownFiles, setOwnFiles] = useState<FileOfStep[]>([]);
  //-- How many students had done any of it when it was opened here.
  const [handedIn, setHandedIn] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [menu, setMenu] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const units = useUnits(form.classIds, homework ? { assignmentId: id, unitId } : { testId: id, unitId });
  const chosenRooms = classrooms.filter((room) => form.classIds.includes(room.id));
  const about = aboutUnit(chosenRooms.find((room) => room.ordering) ?? chosenRooms[0], units.unit);

  // The form as it was opened: leaving with anything else loses work.
  const snapshot = JSON.stringify(form);
  const [opened, setOpened] = useState<string | null>(null);
  useEffect(() => {
    if (!loading && opened === null) setOpened(snapshot);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);
  useUnsavedChanges(opened !== null && snapshot !== opened && !busy);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    (async () => {
      setLoading(true);
      try {
        const [classList, deckList, testList, assignment, test] = await Promise.all([
          teaching.listClassrooms(signal),
          listDecks(signal),
          homework ? teaching.listTests(signal) : [],
          homework && id ? teaching.fetchAssignment(id, signal) : null,
          !homework && (id ?? templateId) ? teaching.fetchTest((id ?? templateId)!, signal) : null,
        ]);
        if (signal.aborted) return;
        const existing = assignment ?? test;
        setDecks(teachable(deckList));
        setTests(testList);
        // An archived class is offered only when it is already set for it, so
        // editing does not silently drop it.
        const keep = new Set(id ? existing?.classroom_ids : []);
        setClassrooms(
          classList.filter((room) => room.teacher_id === userId && (!room.archived || keep.has(room.id))),
        );
        if (existing) {
          const parts = existing.parts.map((part) => partDraft(part, !id));
          setOwnFiles(existing.parts.flatMap((part) => part.file ?? []));
          if (parts.length === 1) setOpen(parts[0].key);
          setForm((current) => ({ ...current, title: existing.title, parts }));
        }
        if (existing && id) set({ classIds: existing.classroom_ids, due_at: inputWhen(existing.due_at) });
        if (assignment) {
          setHandedIn(assignment.submissions?.length ?? 0);
          set({
            description: assignment.instructions,
            passMark: String(Math.round(assignment.min_pass_rate * 100)),
            pass_rule: assignment.pass_rule,
            in_order: assignment.in_order,
          });
        }
        if (test) {
          // How it may be sat comes across from a template too; when it opens
          // and closes, and for whom, does not.
          set({
            description: test.description,
            max_attempts: test.max_attempts ?? null,
            results_shown: test.results_shown ?? 'on_close',
            ...(id ? { available_from: inputWhen(test.available_from) } : { title: t('tests.copyOf', { title: test.title }) }),
          });
        }
      } catch (err) {
        if (signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        if (!signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [homework, id, templateId, t, userId]);

  const add = (kind: StepKind) => {
    const part = newPart(kind, work, about);
    setParts((parts) => [...parts, part]);
    setAdding(false);
    setMenu(null);
    setOpen(part.key);
  };
  // A new test is questions more often than not, so it starts with some.
  const first = id || templateId ? undefined : (start ?? (homework ? undefined : 'questions'));
  // Waits for the unit it goes into, whose kanji it starts from.
  const ready = !loading && (!unitId || units.unit !== null || units.failed);
  useEffect(() => {
    const kind = first && getKind(first);
    if (!ready || !kind || form.parts.length > 0) return;
    const part = newPart(kind, work, about);
    setParts(() => [part]);
    setOpen(part.key);
    setOpened(JSON.stringify({ ...form, parts: [part] }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  const wanted = [...form.classIds].sort().join('\t');
  useEffect(() => {
    if (!wanted) return;
    const controller = new AbortController();
    for (const room of wanted.split('\t')) {
      filesApi
        .listFiles(room, controller.signal)
        .then((answer) => setFiles((current) => ({ ...current, [room]: answer.files })))
        // Without them only the file cannot be chosen, and uploading says why.
        .catch(() => undefined);
    }
    return () => controller.abort();
  }, [wanted]);
  const classFiles = useMemo(() => {
    const of = [...form.classIds.flatMap((room) => files[room] ?? []), ...ownFiles];
    return [...new Map(of.map((file) => [file.id, file])).values()] as ClassFile[];
  }, [form.classIds, files, ownFiles]);
  const upload = async (): Promise<ClassFile | null> => {
    const [room] = form.classIds;
    if (!room) {
      setError(t('homework.fileNeedsClass'));
      return null;
    }
    const file = await pickFile(HANDOUT_TYPES);
    if (!file) return null;
    setError(null);
    setBusy(true);
    try {
      const added = await filesApi.uploadFile(room, file);
      setFiles((current) => ({ ...current, [room]: [...(current[room] ?? []), added] }));
      return added;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      return null;
    } finally {
      setBusy(false);
    }
  };

  const backTo = unitId ? 'plan' : 'work';
  const template = !homework && form.classIds.length === 0;
  // Nobody can start it yet, or ever: no deadline is needed for now.
  const closes = Boolean(form.due_at.trim()) || template || units.waiting;
  const shownOnClose = form.parts.some(
    (part) =>
      part.settings.results_shown === 'on_close' ||
      tests.find((test) => test.id === part.test_id)?.results_shown === 'on_close',
  );
  const needsDeadline = homework && shownOnClose && !closes;
  const sittingProblem = homework ? null : releaseProblem(form.results_shown, form.max_attempts, closes);

  /** What is wrong with it, said here in the teacher's language; the server refuses these too. */
  const problem = (): TranslationKey | null => {
    if (!form.title.trim()) return words.needTitle;
    if (homework && form.classIds.length === 0) return 'homework.needClass';
    if (form.parts.length === 0) return words.nothing;
    for (const part of form.parts) {
      const found = getKind(part.kind)?.problem(part);
      if (found) {
        setOpen(part.key);
        return found;
      }
    }
    if (badWhen(form.due_at) || (!homework && badWhen(form.available_from))) return 'tests.badTime';
    return needsDeadline ? 'homework.testNeedsDeadline' : sittingProblem;
  };

  const save = async () => {
    const found = problem();
    setError(found && t(found));
    if (found) return;
    setBusy(true);
    try {
      const shared = {
        title: form.title.trim(),
        classroom_ids: form.classIds,
        parts: form.parts.map(partInput),
        due_at: parseWhen(form.due_at),
      };
      if (homework) {
        const draft: teaching.AssignmentDraft = {
          ...shared,
          instructions: form.description.trim(),
          pass_rule: form.pass_rule,
          in_order: form.in_order,
          min_pass_rate: Math.max(0, Math.min(100, Number(form.passMark) || 0)) / 100,
        };
        if (id) await teaching.updateAssignment(id, draft);
        else await teaching.createAssignment(draft, units.unit?.id);
      } else {
        const draft: teaching.TestDraft = {
          ...shared,
          description: form.description.trim(),
          available_from: parseWhen(form.available_from),
          max_attempts: form.max_attempts,
          results_shown: form.results_shown,
        };
        // A template is only ever read from; saving from one makes a new test.
        if (id) await teaching.updateTest(id, draft);
        else await teaching.createTest(draft, units.unit?.id);
      }
      // Saved: nothing is lost by leaving.
      navigate('classes', { tab: backTo }, { force: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <Screen centerContent>
        <ActivityIndicator size="large" color={palette.primary} />
      </Screen>
    );
  }

  const classLanguages = [...new Set(chosenRooms.flatMap((room) => room.meaning_language ?? []))];
  const label = (text: string) => <Text style={[styles.label, { color: palette.textMuted }]}>{text}</Text>;
  const hint = (text: string) => <Text style={[styles.hint, { color: palette.textMuted }]}>{text}</Text>;
  // Next to each other they share the width; under each other each has its own height.
  const half = isWide ? styles.half : styles.stacked;
  const when = (field: 'due_at' | 'available_from', name: string, about: string | null) => (
    <View style={half}>
      <TextField
        label={name}
        value={form[field]}
        onChangeText={(typed) => set({ [field]: typed })}
        placeholder={t('tests.availableFromPlaceholder')}
        errorText={badWhen(form[field]) ? t('tests.badTime') : null}
        autoCorrect={false}
        editable={!busy}
      />
      {about ? hint(about) : null}
    </View>
  );

  const partRow = (part: PartDraft, index: number) => {
    const Editor = EDITORS[part.kind];
    const step = asStep(part, decks, classFiles, tests);
    const name = getKind(part.kind)?.name(step, { t, language: meaningLanguage }) ?? part.title;
    const small = (text: string, onPress: () => void, disabled = false) => (
      <Button
        size="sm" variant="ghost" label={text} accessibilityLabel={`${text}: ${name}`} disabled={busy || disabled}
        onPress={() => {
          setMenu(null);
          onPress();
        }}
      />
    );
    return (
      <StepRow
        key={part.key}
        step={step}
        lessons={{}}
        names={new Map()}
        onPress={() => setOpen(open === part.key ? null : part.key)}
        menu={{ open: menu === part.key, onPress: () => setMenu(menu === part.key ? null : part.key) }}
      >
        {menu === part.key ? (
          <View style={styles.row}>
            {small(t('plan.up'), () => setParts((parts) => moved(parts, index, -1)), index === 0)}
            {small(t('plan.down'), () => setParts((parts) => moved(parts, index, 1)), index === form.parts.length - 1)}
            {small(t('plan.duplicate'), () =>
              setParts((parts) => [...parts.slice(0, index + 1), duplicated(part), ...parts.slice(index + 1)]),
            )}
            {small(t('common.delete'), () => setParts((parts) => parts.filter((one) => one.key !== part.key)))}
          </View>
        ) : null}
        {open === part.key && Editor ? (
          <View style={[styles.editor, { borderColor: palette.border }]}>
            <Editor
              draft={part}
              onChange={(fields) =>
                setParts((parts) => parts.map((one) => (one.key === part.key ? { ...one, ...fields } : one)))
              }
              place={work}
              about={about}
              decks={decks}
              classes={chosenRooms}
              work={tests.map((test) => ({ kind: 'test', id: test.id, title: test.title }))}
              files={classFiles}
              onUpload={upload}
              onWrite={() => undefined}
              disabled={busy}
            />
          </View>
        ) : null}
      </StepRow>
    );
  };

  return (
    <Screen>
      <PageHeader title={t(id ? words.edit : words.new)} subtitle={t(templateId ? 'tests.fromTemplateHint' : words.hint)} />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {units.unit ? <Banner>{t('curriculum.goesInto', { title: units.unit.title })}</Banner> : null}
      {id && handedIn > 0 ? <Banner>{t('homework.editHandedIn', { count: handedIn })}</Banner> : null}

      <Card>
        <View style={styles.form}>
          <View style={[styles.pair, !isWide && styles.stack]}>
            <View style={half}>
              <TextField
                label={t(words.title)}
                value={form.title}
                onChangeText={(title) => set({ title })}
                placeholder={t(words.titlePlaceholder)}
                maxLength={128}
                editable={!busy}
              />
            </View>
            <View style={half}>
              {classrooms.length === 0 ? (
                <Banner>{t(words.noClasses)}</Banner>
              ) : (
                <SearchSelect
                  label={t(words.forClasses)}
                  options={classrooms.map((room) => ({
                    value: room.id,
                    label: room.name,
                    hint: room.archived ? t('classes.archived') : t('classes.members', { count: room.member_count }),
                  }))}
                  selected={form.classIds}
                  onChange={(classIds) => set({ classIds })}
                  placeholder={t(words.chooseClasses)}
                  searchPlaceholder={t('select.searchClasses')}
                  noMatches={t('select.noMatches')}
                  removeLabel={(name) => t('select.remove', { name })}
                  disabled={busy}
                />
              )}
            </View>
          </View>
          <TextField
            label={t(words.description, { optional: t('common.optional') })}
            value={form.description}
            onChangeText={(description) => set({ description })}
            placeholder={homework ? undefined : t('tests.descriptionPlaceholder')}
            editable={!busy}
          />
          {/* Picking no class is a real choice, not an oversight, so it is
              named rather than left as an empty selection. */}
          {template ? <Banner tone="info">{t('tests.templateExplain')}</Banner> : null}
        </View>
      </Card>

      <Card>
        <View style={styles.parts}>
          <Text style={[styles.heading, { color: palette.text }]}>{t('work.parts')}</Text>
          {!homework && classLanguages.length > 0
            ? hint(t('tests.classLanguage', { languages: classLanguages.map((code) => languageName(code, t)).join(', ') }))
            : null}
          {form.parts.map(partRow)}
          {adding || form.parts.length === 0 ? (
            <KindPicker place={work} onPick={add} onCancel={form.parts.length > 0 ? () => setAdding(false) : undefined} />
          ) : (
            <View style={styles.row}>
              <Button size="sm" variant="ghost" label={`+ ${t('work.addPart')}`} disabled={busy} onPress={() => setAdding(true)} />
            </View>
          )}
        </View>
      </Card>

      <Card>
        <View style={styles.form}>
          <View style={[styles.pair, !isWide && styles.stack]}>
            {homework ? null : when('available_from', t('tests.availableFrom', { optional: t('common.optional') }), t('tests.availableFromHint'))}
            {when('due_at', t(words.due, { optional: t('common.optional') }), homework ? null : t('tests.dueAtHint'))}
            {homework ? (
              <View style={half}>
                <TextField
                  label={t('homework.passMark')}
                  value={form.passMark}
                  onChangeText={(passMark) => set({ passMark })}
                  keyboardType="number-pad"
                  editable={!busy}
                />
              </View>
            ) : null}
          </View>
          {needsDeadline ? <Banner tone="info">{t('homework.testNeedsDeadline')}</Banner> : null}
          {homework && form.parts.length > 1 ? (
            <View style={[styles.pair, !isWide && styles.stack]}>
              <View style={[half, styles.field]}>
                {label(t('homework.passRule'))}
                <OptionRow<PassRule>
                  size="sm"
                  selected={form.pass_rule}
                  onSelect={(pass_rule) => set({ pass_rule })}
                  choices={[
                    { value: 'each', label: t('homework.passEach') },
                    { value: 'total', label: t('homework.passTotal') },
                  ]}
                />
              </View>
              <View style={[half, styles.field]}>
                {label(t('homework.order'))}
                <OptionRow<'any' | 'turn'>
                  size="sm"
                  selected={form.in_order ? 'turn' : 'any'}
                  onSelect={(order) => set({ in_order: order === 'turn' })}
                  choices={[
                    { value: 'any', label: t('homework.orderAny') },
                    { value: 'turn', label: t('homework.orderInTurn') },
                  ]}
                />
              </View>
            </View>
          ) : null}
          {homework ? null : (
            <SittingFields
              value={form}
              onChange={({ max_attempts = null, results_shown = 'on_close' }) => set({ max_attempts, results_shown })}
              problem={sittingProblem}
              disabled={busy}
            />
          )}
        </View>
      </Card>

      {/* Again by the button: a refused save is seen without scrolling up. */}
      {error ? <Banner tone="error">{error}</Banner> : null}
      <View style={styles.row}>
        <Button
          label={t(template ? 'tests.saveTemplate' : homework && !id ? 'homework.set' : 'common.save')}
          onPress={() => void save()}
          loading={busy}
          fullWidth={!isWide}
        />
        <Button
          label={t('common.cancel')}
          variant="secondary"
          onPress={() => navigate('classes', { tab: backTo })}
          fullWidth={!isWide}
        />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.lg },
  parts: { gap: spacing.sm },
  heading: { fontSize: 18, fontWeight: '700' },
  editor: { borderLeftWidth: 2, paddingLeft: spacing.md, marginLeft: spacing.md, marginBottom: spacing.md, gap: spacing.md },
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  hint: { fontSize: 13, lineHeight: 19 },
  pair: { flexDirection: 'row', gap: spacing.lg },
  stack: { flexDirection: 'column' },
  stacked: { gap: spacing.xs },
  half: { flexGrow: 1, flexShrink: 1, flexBasis: 0, gap: spacing.xs },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
