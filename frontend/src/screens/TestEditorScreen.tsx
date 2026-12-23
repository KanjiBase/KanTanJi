import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import SearchSelect from '../components/SearchSelect';
import TextField from '../components/TextField';
import TypedAnswerFields from '../components/TypedAnswerFields';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { languageName } from '../lib/languages';
import { badWhen, inputWhen, parseWhen } from '../lib/when';
import { useUnits } from '../hooks/useUnits';
import { useNavigation, useUnsavedChanges } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import { isTemplate, type Classroom, type ResultsShown, type Test } from '../types';

type Props = {
  /** Editing an existing test. */
  testId?: string;
  /** Creating a new test prefilled from this template. */
  templateId?: string;
  /** Arrived from a class page: start with that class ticked. */
  classroomId?: string;
  /** The unit of that class a new test goes into. */
  unitId?: string;
};

type QuestionDraft = teaching.QuestionDraft;

/** A limit typed in the box: a whole number from 1 to 100, or '' for none. */
function attemptsOf(text: string): number | null | 'bad' {
  const trimmed = text.trim();
  if (!trimmed) return null;
  const value = Number(trimmed);
  return /^\d+$/.test(trimmed) && value >= 1 && value <= 100 ? value : 'bad';
}

function blankQuestion(answerType: 'choice' | 'text'): QuestionDraft {
  return {
    answer_type: answerType,
    prompt: '',
    prompt_note: '',
    expected_text: answerType === 'text' ? '' : null,
    accept_kana: false,
    kana_answer: null,
    accepted_answers: [],
    points: 1,
    options:
      answerType === 'choice'
        ? [
            { text: '', is_correct: true, note: '' },
            { text: '', is_correct: false, note: '' },
          ]
        : [],
  };
}

/**
 * Writing or editing one test.
 *
 * Three ways in, and the difference is entirely in what gets prefilled:
 *
 * - **no params** — a blank test
 * - **`templateId`** — prefilled from a template, but saved as a *new* test, so
 *   the template itself is never touched
 * - **`testId`** — editing that test in place
 */
export default function TestEditorScreen({ testId, templateId, classroomId, unitId }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { user } = useAuth();
  const userId = user?.id;
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();

  const [classrooms, setClassrooms] = useState<Classroom[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [selectedClasses, setSelectedClasses] = useState<string[]>(
    classroomId ? [classroomId] : [],
  );
  const [availableFrom, setAvailableFrom] = useState('');
  const [dueAt, setDueAt] = useState('');
  const [maxAttempts, setMaxAttempts] = useState('');
  // Shown on closing unless the teacher picks otherwise: that needs a
  // deadline, and the form says so rather than let the answers never come out.
  const [resultsShown, setResultsShown] = useState<ResultsShown>('on_close');
  const [questions, setQuestions] = useState<QuestionDraft[]>([blankQuestion('choice')]);

  const units = useUnits(selectedClasses, { testId, unitId });

  // The form as it was opened: leaving with anything else loses work.
  const snapshot = JSON.stringify([
    title, description, selectedClasses, availableFrom, dueAt, maxAttempts, resultsShown, questions,
  ]);
  const [opened, setOpened] = useState<string | null>(null);
  useEffect(() => {
    if (!loading && opened === null) setOpened(snapshot);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);
  useUnsavedChanges(opened !== null && snapshot !== opened && !busy);

  const draftFrom = useCallback((test: Test) => {
    setTitle(test.title);
    setDescription(test.description);
    // How it may be sat comes across from a template too; when it opens and
    // closes does not.
    setMaxAttempts(test.max_attempts ? String(test.max_attempts) : '');
    setResultsShown(test.results_shown ?? 'on_close');
    setQuestions(
      test.questions.map((question) => ({
        answer_type: question.answer_type,
        prompt: question.prompt,
        prompt_note: question.prompt_note,
        expected_text: question.expected_text,
        // A saved kana form is the tick: the server keeps one only when asked.
        accept_kana: question.kana_answer !== null,
        kana_answer: question.kana_answer,
        accepted_answers: question.accepted_answers.map((row) => ({ ...row })),
        points: question.points,
        options: question.options.map((option) => ({
          text: option.text,
          is_correct: Boolean(option.is_correct),
          note: option.note ?? '',
        })),
      })),
    );
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const classList = await teaching.listClassrooms(controller.signal);
        if (controller.signal.aborted) return;
        const source = testId ?? templateId;
        const test = source ? await teaching.fetchTest(source, controller.signal) : null;
        if (controller.signal.aborted) return;
        // An archived class is offered only when the test is already set for
        // it, so editing does not silently drop it.
        const keep = new Set(testId && test ? test.classroom_ids : []);
        setClassrooms(
          classList.filter((item) => item.teacher_id === userId && (!item.archived || keep.has(item.id))),
        );

        if (test) {
          draftFrom(test);
          if (testId) {
            // Editing: keep where it is set, when it opens and when it closes.
            setSelectedClasses(test.classroom_ids);
            setAvailableFrom(inputWhen(test.available_from));
            setDueAt(inputWhen(test.due_at));
          } else {
            // From a template: the questions come across, the targeting does
            // not — the whole point is to set this copy somewhere new.
            setTitle(t('tests.copyOf', { title: test.title }));
          }
        }
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [testId, templateId, draftFrom, t, userId]);

  const patchQuestion = (index: number, patch: Partial<QuestionDraft>) =>
    setQuestions((current) =>
      current.map((item, position) => (position === index ? { ...item, ...patch } : item)),
    );

  const patchOption = (
    questionIndex: number,
    optionIndex: number,
    patch: Partial<{ text: string; is_correct: boolean; note: string }>,
  ) =>
    setQuestions((current) =>
      current.map((question, position) => {
        if (position !== questionIndex) return question;
        return {
          ...question,
          options: question.options.map((option, index) =>
            index === optionIndex
              ? { ...option, ...patch }
              : // Exactly one option is correct, so marking one clears the rest.
                patch.is_correct
                ? { ...option, is_correct: false }
                : option,
          ),
        };
      }),
    );

  const backTo = unitId ? 'curriculum' : 'tests';
  const savingAsTemplate = selectedClasses.length === 0;

  /** Why the chosen time to show answers can never come, if it cannot. */
  function releaseProblem(limit: number | null | 'bad'): string | null {
    // A template is never sat; the copy made from it is checked when saved.
    if (resultsShown === 'on_close' && !dueAt.trim() && !savingAsTemplate && !units.waiting) {
      return t('tests.resultsNeedDeadline');
    }
    if (resultsShown === 'after_last_attempt' && limit === null) {
      return t('tests.resultsNeedLimit');
    }
    return null;
  }
  const limitNow = attemptsOf(maxAttempts);
  const releaseWarning = releaseProblem(limitNow);

  const save = async () => {
    setError(null);
    if (!title.trim()) {
      setError(t('tests.needTitle'));
      return;
    }
    // Checked before the round trip so a typo in the time is caught in place.
    if (badWhen(availableFrom) || badWhen(dueAt)) {
      setError(t('tests.badTime'));
      return;
    }
    const limit = attemptsOf(maxAttempts);
    if (limit === 'bad') {
      setError(t('tests.badAttempts'));
      return;
    }
    // The server refuses these too; said here, in the teacher's language.
    const problem = releaseProblem(limit);
    if (problem) {
      setError(problem);
      return;
    }

    setBusy(true);
    try {
      const draft = {
        title: title.trim(),
        description: description.trim(),
        classroom_ids: selectedClasses,
        available_from: parseWhen(availableFrom),
        due_at: parseWhen(dueAt),
        max_attempts: limit,
        results_shown: resultsShown,
        questions,
      };
      // A template is only ever read from; saving from one creates a new test.
      if (testId) await teaching.updateTest(testId, draft);
      else await teaching.createTest(draft, units.unit?.id);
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

  const classLanguages = [
    ...new Set(
      classrooms
        .filter((item) => selectedClasses.includes(item.id))
        .flatMap((item) => (item.meaning_language ? [item.meaning_language] : [])),
    ),
  ];

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>
          {testId ? t('tests.edit') : t('tests.new')}
        </Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {templateId ? t('tests.fromTemplateHint') : t('tests.editorHint')}
        </Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {units.unit ? <Banner>{t('curriculum.goesInto', { title: units.unit.title })}</Banner> : null}

      <Card>
        <View style={styles.form}>
          <TextField
            label={t('tests.testTitle')}
            value={title}
            onChangeText={setTitle}
            placeholder={t('tests.testTitlePlaceholder')}
            editable={!busy}
          />
          <TextField
            label={t('tests.descriptionLabel', { optional: t('common.optional') })}
            value={description}
            onChangeText={setDescription}
            placeholder={t('tests.descriptionPlaceholder')}
            editable={!busy}
          />

          {classrooms.length === 0 ? (
            <Banner>{t('tests.noClasses')}</Banner>
          ) : (
            <SearchSelect
              label={t('tests.forClasses')}
              options={classrooms.map((item) => ({
                value: item.id,
                label: item.name,
                hint: item.archived
                  ? t('classes.archived')
                  : t('classes.members', { count: item.member_count }),
              }))}
              selected={selectedClasses}
              onChange={setSelectedClasses}
              placeholder={t('select.chooseClassesOrTemplate')}
              searchPlaceholder={t('select.searchClasses')}
              noMatches={t('select.noMatches')}
              removeLabel={(name) => t('select.remove', { name })}
              disabled={busy}
            />
          )}

          {classLanguages.length > 0 ? (
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t('tests.classLanguage', {
                languages: classLanguages.map((code) => languageName(code, t)).join(', '),
              })}
            </Text>
          ) : null}

          {/* Picking no class is a real choice, not an oversight, so it is
              named rather than left as an empty selection. */}
          {savingAsTemplate ? (
            <Banner tone="info">{t('tests.templateExplain')}</Banner>
          ) : null}

          <TextField
            label={t('tests.availableFrom', { optional: t('common.optional') })}
            value={availableFrom}
            onChangeText={setAvailableFrom}
            placeholder={t('tests.availableFromPlaceholder')}
            editable={!busy}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>
            {t('tests.availableFromHint')}
          </Text>

          <TextField
            label={t('tests.dueAt', { optional: t('common.optional') })}
            value={dueAt}
            onChangeText={setDueAt}
            placeholder={t('tests.availableFromPlaceholder')}
            errorText={badWhen(dueAt) ? t('tests.badTime') : null}
            editable={!busy}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('tests.dueAtHint')}</Text>

          <TextField
            label={t('tests.maxAttempts', { optional: t('common.optional') })}
            value={maxAttempts}
            onChangeText={setMaxAttempts}
            placeholder={t('tests.maxAttemptsPlaceholder')}
            keyboardType="number-pad"
            errorText={limitNow === 'bad' ? t('tests.badAttempts') : null}
            editable={!busy}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('tests.maxAttemptsHint')}</Text>

          <View style={styles.field}>
            <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
              {t('tests.resultsShown')}
            </Text>
            <OptionRow<ResultsShown>
              choices={[
                { value: 'on_close', label: t('tests.resultsOnClose') },
                { value: 'after_last_attempt', label: t('tests.resultsAfterLast') },
                { value: 'after_submit', label: t('tests.resultsAfterSubmit') },
              ]}
              selected={resultsShown}
              onSelect={setResultsShown}
            />
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {resultsShown === 'on_close'
                ? t('tests.resultsOnCloseHint')
                : resultsShown === 'after_last_attempt'
                  ? t('tests.resultsAfterLastHint')
                  : t('tests.resultsAfterSubmitHint')}
            </Text>
            {releaseWarning ? <Banner tone="info">{releaseWarning}</Banner> : null}
          </View>
        </View>
      </Card>

      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('tests.questions')}</Text>

        {questions.map((question, index) => (
          <Card key={index}>
            <View style={styles.form}>
              <View style={styles.questionHead}>
                <Text style={[styles.questionTitle, { color: palette.text }]}>
                  {t('tests.question', { index: index + 1 })}
                </Text>
                <Pressable
                  accessibilityRole="button"
                  onPress={() =>
                    setQuestions((current) => current.filter((_, position) => position !== index))
                  }
                >
                  <Text style={[styles.remove, { color: palette.danger }]}>
                    {t('tests.removeQuestion')}
                  </Text>
                </Pressable>
              </View>

              <TextField
                label={t('tests.prompt')}
                value={question.prompt}
                onChangeText={(value) => patchQuestion(index, { prompt: value })}
                placeholder={t('tests.promptPlaceholder')}
                editable={!busy}
              />
              <TextField
                label={t('tests.promptNote', { optional: t('common.optional') })}
                value={question.prompt_note}
                onChangeText={(value) => patchQuestion(index, { prompt_note: value })}
                placeholder={t('tests.promptNotePlaceholder')}
                editable={!busy}
              />
              <TextField
                label={t('tests.pointsLabel')}
                value={String(question.points)}
                onChangeText={(value) =>
                  patchQuestion(index, { points: Math.max(0.5, Number(value) || 1) })
                }
                keyboardType="numeric"
                editable={!busy}
              />

              {question.answer_type === 'text' ? (
                <TypedAnswerFields
                  question={question}
                  onChange={(patch) => patchQuestion(index, patch)}
                  busy={busy}
                />
              ) : (
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                    {t('tests.options')}
                  </Text>
                  {question.options.map((option, optionIndex) => (
                    <View key={optionIndex} style={styles.optionBlock}>
                      <View style={styles.optionRow}>
                        <Pressable
                          accessibilityRole="radio"
                          accessibilityState={{ selected: option.is_correct }}
                          accessibilityLabel={t('tests.markCorrect')}
                          onPress={() => patchOption(index, optionIndex, { is_correct: true })}
                          style={styles.checkHit}
                        >
                          <Checkbox state={option.is_correct ? 'checked' : 'unchecked'} size={20} />
                        </Pressable>
                        <View style={styles.grow}>
                          <TextField
                            label=""
                            value={option.text}
                            onChangeText={(value) => patchOption(index, optionIndex, { text: value })}
                            placeholder={t('tests.optionPlaceholder')}
                            editable={!busy}
                          />
                        </View>
                        <Pressable
                          accessibilityRole="button"
                          onPress={() =>
                            patchQuestion(index, {
                              options: question.options.filter((_, i) => i !== optionIndex),
                            })
                          }
                        >
                          <Text style={[styles.removeOption, { color: palette.danger }]}>×</Text>
                        </Pressable>
                      </View>
                      {/* Why a wrong option is wrong, for the student's results page.
                          The right one needs none; a note typed before the option was
                          marked right is kept, in case it is unmarked again. */}
                      {option.is_correct ? null : (
                        <View style={styles.optionNote}>
                          <TextField
                            label=""
                            value={option.note}
                            onChangeText={(value) => patchOption(index, optionIndex, { note: value })}
                            placeholder={t('tests.optionNotePlaceholder')}
                            accessibilityLabel={t('tests.optionNoteLabel')}
                            maxLength={500}
                            editable={!busy}
                          />
                        </View>
                      )}
                    </View>
                  ))}
                  <Button
                    label={t('tests.addOption')}
                    variant="ghost"
                    onPress={() =>
                      patchQuestion(index, {
                        options: [...question.options, { text: '', is_correct: false, note: '' }],
                      })
                    }
                  />
                </View>
              )}
            </View>
          </Card>
        ))}

        <View style={styles.rowActions}>
          <Button
            label={t('tests.addChoice')}
            variant="secondary"
            onPress={() => setQuestions((current) => [...current, blankQuestion('choice')])}
          />
          <Button
            label={t('tests.addText')}
            variant="secondary"
            onPress={() => setQuestions((current) => [...current, blankQuestion('text')])}
          />
        </View>
      </View>

      {/* Again by the button: a refused save is seen without scrolling up. */}
      {error ? <Banner tone="error">{error}</Banner> : null}

      <View style={styles.rowActions}>
        <Button
          label={savingAsTemplate ? t('tests.saveTemplate') : t('common.save')}
          onPress={save}
          loading={busy}
          disabled={questions.length === 0}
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
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  form: { gap: spacing.lg },
  section: { gap: spacing.lg },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  questionHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  questionTitle: { fontSize: 17, fontWeight: '700' },
  remove: { fontSize: 14, fontWeight: '600' },
  removeOption: { fontSize: 22, fontWeight: '700', paddingHorizontal: spacing.sm },
  optionBlock: { gap: spacing.xs },
  optionRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  // Under the option's text: past the tick box, short of the remove button.
  optionNote: { marginLeft: 20 + spacing.xs * 2 + spacing.sm, marginRight: 22 + spacing.sm * 3 },
  checkHit: { padding: spacing.xs },
  grow: { flexGrow: 1, flexShrink: 1 },
  hint: { fontSize: 13, lineHeight: 19 },
  rowActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
