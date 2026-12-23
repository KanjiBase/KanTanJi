import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { fetchDeck, listDecks } from '../api/decks';
import TagPicker from '../components/TagPicker';
import { countTags, deckTags, type TagCount } from '../lib/tags';
import { canPractise, DEFAULT_MODE, exercisePool, EXERCISES } from '../exercises/registry';
import { deckVocab } from '../offline/generators';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import LanguagePicker from '../components/LanguagePicker';
import LessonPicker from '../components/LessonPicker';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import SearchSelect from '../components/SearchSelect';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { defaultLanguages } from '../lib/homeworkLanguage';
import { languageName, titleOf } from '../lib/languages';
import { badWhen, inputWhen, parseWhen } from '../lib/when';
import { useUnits } from '../hooks/useUnits';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import {
  isTemplate,
  type AssignmentKind,
  type Classroom,
  type DeckDetail,
  type DeckMeta,
  type Lesson,
  type TestForTeacher,
} from '../types';

type Props = {
  /** Editing this homework. Without it, new homework is written. */
  assignmentId?: string;
  /** Arrived from a class page: start with that class chosen. */
  classroomId?: string;
  /** The unit of that class new homework goes into. */
  unitId?: string;
};

/**
 * Writing or editing one piece of homework.
 *
 * Its own page, like the test editor, rather than a form at the bottom of a
 * class: homework can now be set for several classes at once, so it does not
 * belong to any one class's page.
 *
 * Everything can be changed after it is set, the exercise included. Attempts
 * already handed in keep the marks they were given.
 */
export default function HomeworkEditorScreen({ assignmentId, classroomId, unitId }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { user } = useAuth();
  const userId = user?.id;
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [classrooms, setClassrooms] = useState<Classroom[]>([]);
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [tests, setTests] = useState<TestForTeacher[]>([]);
  //-- How many students had handed the homework in when it was opened here.
  const [handedIn, setHandedIn] = useState(0);

  const [title, setTitle] = useState('');
  const [instructions, setInstructions] = useState('');
  const [classIds, setClassIds] = useState<string[]>(classroomId ? [classroomId] : []);
  const [kind, setKind] = useState<AssignmentKind>('deck_practice');
  const [deckId, setDeckId] = useState<string | null>(null);
  const [mode, setMode] = useState(DEFAULT_MODE);
  const [questionCount, setQuestionCount] = useState('10');
  //-- Course decks: the lessons covered (none chosen = all) and whether only
  //-- words the class can already read are asked.
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [lessonKeys, setLessonKeys] = useState<string[]>([]);
  const [readableOnly, setReadableOnly] = useState(false);
  //-- Only a course knows which words use kanji not taught yet.
  const [isCourse, setIsCourse] = useState(false);
  //-- The deck's word tags, and the ones the homework practises (none = any word).
  const [deckTagList, setDeckTagList] = useState<TagCount[]>([]);
  //-- The chosen deck in full, to count its tags over the chosen lessons.
  const [deckDetail, setDeckDetail] = useState<DeckDetail | null>(null);
  const [labels, setLabels] = useState<string[]>([]);
  //-- The languages a student may see meanings in; until chosen, those of
  //-- the classes.
  const [pickedLanguages, setPickedLanguages] = useState<string[] | null>(null);
  const [testId, setTestId] = useState<string | null>(null);
  const [dueAt, setDueAt] = useState('');
  const [passMark, setPassMark] = useState('60');
  //-- A deck of the teacher's own, not shared with some of the chosen
  //-- classes: their students could not open it. Asked about before saving.
  const [unshared, setUnshared] = useState<Classroom[] | null>(null);

  const units = useUnits(classIds, { assignmentId, unitId });

  // The form as it was opened: leaving with anything else loses work.
  const snapshot = JSON.stringify([
    title, instructions, classIds, kind, deckId, mode, questionCount,
    lessonKeys, readableOnly, labels, pickedLanguages, testId, dueAt, passMark,
  ]);
  const [opened, setOpened] = useState<string | null>(null);
  useEffect(() => {
    if (!loading && opened === null) setOpened(snapshot);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);
  useUnsavedChanges(opened !== null && snapshot !== opened && !busy);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      try {
        const [classList, deckList, testList, existing] = await Promise.all([
          teaching.listClassrooms(controller.signal),
          listDecks(controller.signal),
          teaching.listTests(controller.signal),
          assignmentId ? teaching.fetchAssignment(assignmentId, controller.signal) : null,
        ]);
        if (controller.signal.aborted) return;
        setDecks(deckList);
        setTests(testList);
        // An archived class is offered only when the homework is already
        // set for it, so editing does not silently drop it.
        const keep = new Set(existing?.classroom_ids ?? []);
        setClassrooms(
          classList.filter((item) => item.teacher_id === userId && (!item.archived || keep.has(item.id))),
        );
        if (existing) {
          setTitle(existing.title);
          setInstructions(existing.instructions);
          setClassIds(existing.classroom_ids);
          setKind(existing.kind);
          setDeckId(existing.deck_id);
          setMode(existing.mode ?? DEFAULT_MODE);
          setQuestionCount(String(existing.question_count ?? 10));
          setLessonKeys(existing.lesson_keys ?? []);
          setReadableOnly(existing.max_level === 0);
          setLabels(existing.labels ?? []);
          setPickedLanguages(existing.meaning_languages ?? null);
          setTestId(existing.test_id);
          setDueAt(inputWhen(existing.due_at));
          setPassMark(String(Math.round(existing.min_pass_rate * 100)));
          setHandedIn(existing.submissions?.length ?? 0);
        }
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [assignmentId, t, userId]);

  // The chosen deck's lessons (a course's, or a personal deck's own) and its word tags.
  useEffect(() => {
    setLessons([]);
    setDeckTagList([]);
    setDeckDetail(null);
    setIsCourse(false);
    if (!deckId) return;
    let cancelled = false;
    fetchDeck(deckId)
      .then((deck) => {
        if (cancelled) return;
        setLessons(deck.lessons ?? []);
        setIsCourse(deck.kind === 'library');
        setDeckTagList(deckTags(deck));
        setDeckDetail(deck);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [deckId]);

  const chooseDeck = (id: string | null) => {
    if (id === deckId) return;
    // Lessons belong to a deck; another deck's keys mean nothing.
    setLessonKeys([]);
    setReadableOnly(false);
    setDeckId(id);
  };

  const languages = deckDetail?.languages ?? [];
  const picked = languages.filter((code) => pickedLanguages?.includes(code));
  const allowed =
    picked.length > 0
      ? picked
      : defaultLanguages(classrooms.filter((item) => classIds.includes(item.id)), languages);
  const allowedKey = allowed.join();
  const wordsPerLanguage = useMemo(
    () =>
      (deckDetail && allowedKey ? allowedKey.split(',') : []).map((language) => ({
        language,
        words: exercisePool(deckDetail!, mode, {
          lessonKeys,
          maxLevel: isCourse && readableOnly ? 0 : null,
          labels,
          language,
        }).length,
      })),
    [deckDetail, mode, lessonKeys, isCourse, readableOnly, labels, allowedKey],
  );
  // A language a student may choose has to have something to ask.
  const tooFew =
    kind === 'deck_practice' ? wordsPerLanguage.find((item) => !canPractise(mode, item.words)) : undefined;
  const tagLanguage = allowed[0] ?? meaningLanguage;

  // Tags of the words the chosen lessons and level put in play.
  const tagsInPlay = useMemo(
    () =>
      deckDetail
        ? countTags(
            deckVocab(deckDetail, {
              lessonKeys,
              maxLevel: isCourse && readableOnly ? 0 : null,
              language: tagLanguage,
            }),
          )
        : [],
    [deckDetail, lessonKeys, isCourse, readableOnly, tagLanguage],
  );

  const save = async () => {
    setError(null);
    if (!validate()) return;
    setBusy(true);
    try {
      const missing = await classesWithoutDeck();
      if (missing.length > 0) {
        // Asked first; the answer saves (or not) from the dialog.
        setUnshared(missing);
        return;
      }
      await submit();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  /**
   * The chosen classes the deck is not shared with, when it is a deck of the
   * teacher's own: a student only sees a personal deck shared with their
   * class, so homework on it would be homework they cannot open. Library
   * courses are open to everyone and need no sharing.
   */
  const classesWithoutDeck = async (): Promise<Classroom[]> => {
    if (kind !== 'deck_practice' || !deckId) return [];
    const deck = decks.find((item) => item.id === deckId);
    if (!deck || !deck.is_owner || !deck.is_custom) return [];
    const details = await Promise.all(classIds.map((id) => teaching.fetchClassroom(id)));
    return details.filter((detail) => !detail.deck_ids.includes(deckId));
  };

  /** Share the deck with the classes that lack it, then save. */
  const shareThenSave = async () => {
    const missing = unshared ?? [];
    setUnshared(null);
    if (!deckId) return;
    setBusy(true);
    setError(null);
    try {
      await Promise.all(missing.map((classroom) => teaching.shareDeck(classroom.id, deckId)));
      await submit();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  // A test that shows answers on closing closes, as homework, at the
  // homework's deadline: without one its answers would never come out.
  const chosenTest = kind === 'test' ? tests.find((item) => item.id === testId) : undefined;
  const needsDeadline = chosenTest?.results_shown === 'on_close' && !dueAt.trim() && !units.waiting;

  const backTo = unitId ? 'curriculum' : 'homework';

  const validate = (): boolean => {
    if (!title.trim()) {
      setError(t('homework.needTitle'));
      return false;
    }
    if (classIds.length === 0) {
      setError(t('homework.needClass'));
      return false;
    }
    if (badWhen(dueAt)) {
      setError(t('tests.badTime'));
      return false;
    }
    if (needsDeadline) {
      setError(t('homework.testNeedsDeadline'));
      return false;
    }
    return true;
  };

  /** Create or update the homework; the caller handles busy and errors. */
  const submit = async () => {
    const deck = kind === 'deck_practice';
    const draft: teaching.AssignmentDraft = {
      title: title.trim(),
      instructions: instructions.trim(),
      classroom_ids: classIds,
      kind,
      deck_id: deck ? deckId : null,
      mode: deck ? mode : null,
      question_count: deck ? Math.max(1, Math.min(50, Number(questionCount) || 10)) : null,
      lesson_keys: deck && lessons.length > 0 && lessonKeys.length > 0 ? lessonKeys : null,
      max_level: deck && isCourse && lessons.length > 0 && readableOnly ? 0 : null,
      // Only tags the deck still has: one dropped since cannot narrow anything.
      labels: deck && labels.some((tag) => deckTagList.some((item) => item.tag === tag))
        ? labels.filter((tag) => deckTagList.some((item) => item.tag === tag))
        : null,
      meaning_languages: deck && allowed.length > 0 ? allowed : null,
      test_id: deck ? null : testId,
      due_at: parseWhen(dueAt),
      min_pass_rate: Math.max(0, Math.min(100, Number(passMark) || 0)) / 100,
    };
    if (assignmentId) await teaching.updateAssignment(assignmentId, draft);
    else await teaching.createAssignment(draft, units.unit?.id);
    // Saved: nothing is lost by leaving.
    navigate('classes', { tab: backTo }, { force: true });
  };

  if (loading) {
    return (
      <Screen centerContent>
        <ActivityIndicator size="large" color={palette.primary} />
      </Screen>
    );
  }

  const chosenDeck = decks.find((item) => item.id === deckId);
  const canSave =
    title.trim().length > 0 &&
    classIds.length > 0 &&
    !tooFew &&
    (kind === 'deck_practice' ? Boolean(deckId) : Boolean(testId));

  return (
    <Screen>
      <PageHeader
        title={assignmentId ? t('homework.edit') : t('homework.new')}
        subtitle={t('homework.editorHint')}
      />

      {error ? <Banner tone="error">{error}</Banner> : null}
      {units.unit ? <Banner>{t('curriculum.goesInto', { title: units.unit.title })}</Banner> : null}
      {assignmentId && handedIn > 0 ? (
        <Banner tone="info">{t('homework.editHandedIn', { count: handedIn })}</Banner>
      ) : null}

      <Card>
        <View style={styles.form}>
          <TextField
            label={t('homework.homeworkTitle')}
            value={title}
            onChangeText={setTitle}
            placeholder={t('homework.homeworkTitlePlaceholder')}
            editable={!busy}
          />
          <TextField
            label={t('homework.instructions', { optional: t('common.optional') })}
            value={instructions}
            onChangeText={setInstructions}
            editable={!busy}
          />
          {classrooms.length === 0 ? (
            <Banner>{t('homework.noClasses')}</Banner>
          ) : (
            <SearchSelect
              label={t('homework.forClasses')}
              options={classrooms.map((item) => ({
                value: item.id,
                label: item.name,
                hint: item.archived
                  ? t('classes.archived')
                  : t('classes.members', { count: item.member_count }),
              }))}
              selected={classIds}
              onChange={setClassIds}
              placeholder={t('select.chooseClasses')}
              searchPlaceholder={t('select.searchClasses')}
              noMatches={t('select.noMatches')}
              removeLabel={(name) => t('select.remove', { name })}
              disabled={busy}
            />
          )}
        </View>
      </Card>

      <Card>
        <View style={styles.form}>
          <View style={styles.field}>
            <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>{t('homework.kind')}</Text>
            <OptionRow<AssignmentKind>
              selected={kind}
              onSelect={setKind}
              choices={[
                { value: 'deck_practice', label: t('homework.kindDeck') },
                { value: 'test', label: t('homework.kindTest') },
              ]}
            />
          </View>

          {kind === 'deck_practice' ? (
            <>
              <SearchSelect
                multiple={false}
                label={t('homework.chooseDeck')}
                options={decks.map((deck) => ({ value: deck.id, label: titleOf(deck, meaningLanguage) }))}
                selected={deckId ? [deckId] : []}
                onChange={(values) => chooseDeck(values[0] ?? null)}
                placeholder={t('select.chooseDeck')}
                searchPlaceholder={t('select.searchDecks')}
                noMatches={t('select.noMatches')}
                disabled={busy}
              />
              <View style={styles.field}>
                <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                  {t('homework.chooseMode')}
                </Text>
                <OptionRow
                  selected={mode}
                  onSelect={setMode}
                  choices={EXERCISES.filter((exercise) => exercise.homework).map((exercise) => ({
                    value: exercise.key,
                    label: t(exercise.homeworkLabelKey),
                  }))}
                />
              </View>
              {lessons.length > 0 ? (
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                    {t('homework.chooseLessons')}
                  </Text>
                  <LessonPicker lessons={lessons} selected={lessonKeys} onChange={setLessonKeys} />
                  <Text style={[styles.hint, { color: palette.textMuted }]}>
                    {lessonKeys.length === 0
                      ? t('homework.allLessons')
                      : t('homework.someLessons', { count: lessonKeys.length })}
                  </Text>
                  {isCourse ? (
                    <OptionRow<'all' | 'readable'>
                      selected={readableOnly ? 'readable' : 'all'}
                      onSelect={(value) => setReadableOnly(value === 'readable')}
                      choices={[
                        { value: 'all', label: t('practice.wordsAll') },
                        { value: 'readable', label: t('practice.wordsReadable') },
                      ]}
                    />
                  ) : null}
                </View>
              ) : null}
              {deckTagList.length > 0 ? (
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>{t('tags.chooseTags')}</Text>
                  <TagPicker tags={tagsInPlay} selected={labels} onChange={setLabels} />
                  <Text style={[styles.hint, { color: palette.textMuted }]}>
                    {labels.length ? t('tags.someHint') : t('tags.anyHint')}
                  </Text>
                </View>
              ) : null}
              {languages.length > 0 ? (
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>{t('homework.allowedLanguages')}</Text>
                  <LanguagePicker languages={languages} selected={allowed} onChange={setPickedLanguages} />
                  <Text style={[styles.hint, { color: tooFew ? palette.danger : palette.textMuted }]}>
                    {tooFew
                      ? t('homework.nothingInLanguage', { language: languageName(tooFew.language, t) })
                      : t('homework.languagesHint', {
                          words: wordsPerLanguage
                            .map((item) => `${languageName(item.language, t)} ${item.words}`)
                            .join(', '),
                        })}
                  </Text>
                </View>
              ) : null}
              <TextField
                label={t('homework.questionCount')}
                value={questionCount}
                onChangeText={setQuestionCount}
                keyboardType="number-pad"
                editable={!busy}
              />
            </>
          ) : (
            <View style={styles.field}>
              {tests.length === 0 ? (
                <Banner>{t('tests.none')}</Banner>
              ) : (
                <SearchSelect
                  multiple={false}
                  label={t('homework.chooseTest')}
                  options={tests.map((test) => ({
                    value: test.id,
                    label: test.title,
                    hint: [
                      t('tests.summary', { count: test.question_count, points: test.total_points }),
                      isTemplate(test) ? t('tests.templateTag') : test.classroom_names.join(', '),
                    ]
                      .filter(Boolean)
                      .join(' · '),
                  }))}
                  selected={testId ? [testId] : []}
                  onChange={(values) => setTestId(values[0] ?? null)}
                  placeholder={t('select.chooseTest')}
                  searchPlaceholder={t('select.searchTests')}
                  noMatches={t('select.noMatches')}
                  disabled={busy}
                />
              )}
              <View style={styles.inlineAction}>
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('tests.new')}
                  onPress={() => navigate('testEditor', { classroomId: classIds[0] })}
                />
              </View>
            </View>
          )}
        </View>
      </Card>

      <Card>
        <View style={[styles.twoUp, !isWide && styles.stack]}>
          <View style={styles.grow}>
            <TextField
              label={t('homework.dueDateOptional', { optional: t('common.optional') })}
              value={dueAt}
              onChangeText={setDueAt}
              placeholder={t('homework.dueDatePlaceholder')}
              errorText={badWhen(dueAt) ? t('tests.badTime') : null}
              editable={!busy}
            />
            {needsDeadline ? <Banner tone="info">{t('homework.testNeedsDeadline')}</Banner> : null}
          </View>
          <View style={styles.grow}>
            <TextField
              label={t('homework.passMark')}
              value={passMark}
              onChangeText={setPassMark}
              keyboardType="number-pad"
              editable={!busy}
            />
          </View>
        </View>
      </Card>

      {/* Again by the button: a refused save is seen without scrolling up. */}
      {error ? <Banner tone="error">{error}</Banner> : null}

      <View style={styles.rowActions}>
        <Button
          label={assignmentId ? t('common.save') : t('homework.set')}
          onPress={save}
          loading={busy}
          disabled={!canSave}
          fullWidth={!isWide}
        />
        <Button
          label={t('common.cancel')}
          variant="secondary"
          onPress={() => navigate('classes', { tab: backTo })}
          fullWidth={!isWide}
        />
      </View>

      {/* The deck is the teacher's own and some of the classes cannot see it.
          Sharing it is what makes the homework doable; cancelling goes back
          to the form, with nothing saved. */}
      <ConfirmDialog
        visible={unshared !== null}
        title={t('homework.unsharedTitle')}
        message={t('homework.unsharedBody', {
          deck: chosenDeck ? titleOf(chosenDeck, meaningLanguage) : '',
          classes: (unshared ?? []).map((item) => item.name).join(', '),
        })}
        confirmLabel={t('homework.shareAndSave')}
        cancelLabel={t('homework.keepEditing')}
        onCancel={() => setUnshared(null)}
        onConfirm={() => void shareThenSave()}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  hint: { fontSize: 13, lineHeight: 19 },
  inlineAction: { flexDirection: 'row' },
  twoUp: { flexDirection: 'row', gap: spacing.md },
  stack: { flexDirection: 'column' },
  grow: { flexGrow: 1, flexShrink: 1, flexBasis: 0 },
  rowActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
