import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Checkbox from '../components/Checkbox';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import TypedAnswerFields from '../components/TypedAnswerFields';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import { isTemplate, type Classroom, type Test } from '../types';

type Props = {
  /** Editing an existing test. */
  testId?: string;
  /** Creating a new test prefilled from this template. */
  templateId?: string;
  /** Arrived from a class page: start with that class ticked. */
  classroomId?: string;
};

type QuestionDraft = teaching.QuestionDraft;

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
            { text: '', is_correct: true },
            { text: '', is_correct: false },
          ]
        : [],
  };
}

/** Parses `YYYY-MM-DD HH:MM` (or an ISO string) into an ISO timestamp. */
function parseWhen(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = new Date(trimmed.includes('T') ? trimmed : trimmed.replace(' ', 'T'));
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

/** Renders an ISO timestamp back into the format the field above accepts. */
function formatWhen(iso: string | null): string {
  if (!iso) return '';
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return '';
  const pad = (value: number) => String(value).padStart(2, '0');
  return (
    `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())} ` +
    `${pad(when.getHours())}:${pad(when.getMinutes())}`
  );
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
export default function TestEditorScreen({ testId, templateId, classroomId }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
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
  const [questions, setQuestions] = useState<QuestionDraft[]>([blankQuestion('choice')]);

  const draftFrom = useCallback((test: Test) => {
    setTitle(test.title);
    setDescription(test.description);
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
        setClassrooms(classList.filter((item) => !item.archived));

        const source = testId ?? templateId;
        if (source) {
          const test = await teaching.fetchTest(source, controller.signal);
          if (controller.signal.aborted) return;
          draftFrom(test);
          if (testId) {
            // Editing: keep where it is set and when it opens.
            setSelectedClasses(test.classroom_ids);
            setAvailableFrom(formatWhen(test.available_from));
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
  }, [testId, templateId, draftFrom, t]);

  const patchQuestion = (index: number, patch: Partial<QuestionDraft>) =>
    setQuestions((current) =>
      current.map((item, position) => (position === index ? { ...item, ...patch } : item)),
    );

  const patchOption = (
    questionIndex: number,
    optionIndex: number,
    patch: Partial<{ text: string; is_correct: boolean }>,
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

  const toggleClass = (id: string) =>
    setSelectedClasses((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );

  const save = async () => {
    setError(null);
    if (!title.trim()) {
      setError(t('tests.needTitle'));
      return;
    }
    // Checked before the round trip so a typo in the time is caught in place.
    if (availableFrom.trim() && parseWhen(availableFrom) === null) {
      setError(t('tests.badTime'));
      return;
    }

    setBusy(true);
    try {
      const draft = {
        title: title.trim(),
        description: description.trim(),
        classroom_ids: selectedClasses,
        available_from: parseWhen(availableFrom),
        questions,
      };
      // A template is only ever read from; saving from one creates a new test.
      if (testId) await teaching.updateTest(testId, draft);
      else await teaching.createTest(draft);
      navigate('tests');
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

  const savingAsTemplate = selectedClasses.length === 0;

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

          <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
            {t('tests.forClasses')}
          </Text>
          {classrooms.length === 0 ? (
            <Banner>{t('tests.noClasses')}</Banner>
          ) : (
            <View style={styles.classList}>
              {classrooms.map((item) => {
                const picked = selectedClasses.includes(item.id);
                return (
                  <Pressable
                    key={item.id}
                    accessibilityRole="checkbox"
                    accessibilityState={{ checked: picked }}
                    onPress={() => toggleClass(item.id)}
                    style={({ hovered }: any) => [
                      styles.classRow,
                      {
                        backgroundColor: picked ? palette.primarySoft : palette.surface,
                        borderColor: picked
                          ? palette.primary
                          : hovered
                            ? palette.textMuted
                            : palette.border,
                      },
                    ]}
                  >
                    <Checkbox state={picked ? 'checked' : 'unchecked'} size={20} />
                    <Text style={[styles.className, { color: palette.text }]} numberOfLines={1}>
                      {item.name}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          )}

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
                    <View key={optionIndex} style={styles.optionRow}>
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
                  ))}
                  <Button
                    label={t('tests.addOption')}
                    variant="ghost"
                    onPress={() =>
                      patchQuestion(index, {
                        options: [...question.options, { text: '', is_correct: false }],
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
          onPress={() => navigate('tests')}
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
  classList: { gap: spacing.sm },
  classRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  className: { fontSize: 15, fontWeight: '600', flexShrink: 1 },
  questionHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  questionTitle: { fontSize: 17, fontWeight: '700' },
  remove: { fontSize: 14, fontWeight: '600' },
  removeOption: { fontSize: 22, fontWeight: '700', paddingHorizontal: spacing.sm },
  optionRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  checkHit: { padding: spacing.xs },
  grow: { flexGrow: 1, flexShrink: 1 },
  hint: { fontSize: 13, lineHeight: 19 },
  rowActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
