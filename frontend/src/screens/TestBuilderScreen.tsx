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
import TextField from '../components/TextField';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import type { Classroom, Test } from '../types';

type Props = { classroomId?: string; editTestId?: string };

type QuestionDraft = teaching.QuestionDraft;

function blankQuestion(answerType: 'choice' | 'text'): QuestionDraft {
  return {
    answer_type: answerType,
    prompt: '',
    prompt_note: '',
    expected_text: answerType === 'text' ? '' : null,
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

export default function TestBuilderScreen({ classroomId, editTestId }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();

  const [tests, setTests] = useState<Test[]>([]);
  const [classrooms, setClassrooms] = useState<Classroom[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<string | null>(editTestId ?? null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [targetClass, setTargetClass] = useState<string>(classroomId ?? '');
  const [questions, setQuestions] = useState<QuestionDraft[]>([blankQuestion('choice')]);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    const [testList, classList] = await Promise.all([
      teaching.listTests(signal),
      teaching.listClassrooms(signal),
    ]);
    if (signal?.aborted) return;
    setTests(testList);
    setClassrooms(classList);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        await refresh(controller.signal);
        if (editTestId) {
          const existing = await teaching.fetchTest(editTestId, controller.signal);
          if (controller.signal.aborted) return;
          loadIntoForm(existing);
        }
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [editTestId, refresh, t]);

  const loadIntoForm = (test: Test) => {
    setEditingId(test.id);
    setTitle(test.title);
    setDescription(test.description);
    setTargetClass(test.classroom_id ?? '');
    setQuestions(
      test.questions.map((question) => ({
        answer_type: question.answer_type,
        prompt: question.prompt,
        prompt_note: question.prompt_note,
        expected_text: question.expected_text,
        points: question.points,
        options: question.options.map((option) => ({
          text: option.text,
          is_correct: Boolean(option.is_correct),
        })),
      })),
    );
  };

  const reset = () => {
    setEditingId(null);
    setTitle('');
    setDescription('');
    setQuestions([blankQuestion('choice')]);
    setNotice(null);
    setError(null);
  };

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

  const save = async () => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const payload = {
        title: title.trim(),
        description: description.trim(),
        classroom_id: targetClass || null,
        questions,
      };
      const saved = editingId
        ? await teaching.updateTest(editingId, payload)
        : await teaching.createTest(payload);
      setEditingId(saved.id);
      setNotice(
        t('tests.saved', {
          title: saved.title,
          count: saved.question_count,
          points: saved.total_points,
        }),
      );
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (test: Test) => {
    setError(null);
    try {
      await teaching.deleteTest(test.id);
      if (editingId === test.id) reset();
      setNotice(t('tests.deleted', { title: test.title }));
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  };

  if (loading) {
    return (
      <Screen centerContent>
        <ActivityIndicator size="large" color={palette.primary} />
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('tests.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('tests.subtitle')}</Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {tests.length > 0 ? (
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('tests.title')}</Text>
          {tests.map((test) => (
            <Card key={test.id}>
              <View style={[styles.savedRow, !isWide && styles.stack]}>
                <View style={styles.grow}>
                  <Text style={[styles.savedTitle, { color: palette.text }]}>
                    {test.title}
                    {editingId === test.id ? (
                      <Text style={{ color: palette.primary }}>{t('decks.editing')}</Text>
                    ) : null}
                  </Text>
                  <Text style={[styles.meta, { color: palette.textMuted }]}>
                    {t('tests.summary', {
                      count: test.question_count,
                      points: test.total_points,
                    })}
                  </Text>
                </View>
                <View style={styles.rowActions}>
                  <Button
                    label={t('common.edit')}
                    variant="secondary"
                    onPress={() => loadIntoForm(test)}
                  />
                  <Button label={t('common.delete')} variant="ghost" onPress={() => remove(test)} />
                </View>
              </View>
            </Card>
          ))}
        </View>
      ) : (
        <Banner>{t('tests.none')}</Banner>
      )}

      <Card>
        <View style={styles.form}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {editingId ? t('tests.edit') : t('tests.new')}
          </Text>

          <TextField
            label={t('tests.testTitle')}
            value={title}
            onChangeText={setTitle}
            placeholder={t('tests.testTitlePlaceholder')}
            editable={!busy}
          />
          <TextField
            label={t('classes.description', { optional: t('common.optional') })}
            value={description}
            onChangeText={setDescription}
            placeholder={t('tests.descriptionPlaceholder')}
            editable={!busy}
          />

          {classrooms.length > 0 ? (
            <View style={styles.field}>
              <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                {t('tests.forClass')}
              </Text>
              <OptionRow
                selected={targetClass}
                onSelect={setTargetClass}
                choices={[
                  { value: '', label: t('common.none') },
                  ...classrooms.map((item) => ({ value: item.id, label: item.name })),
                ]}
              />
            </View>
          ) : null}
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
                <>
                  <TextField
                    label={t('tests.expected')}
                    value={question.expected_text ?? ''}
                    onChangeText={(value) => patchQuestion(index, { expected_text: value })}
                    placeholder={t('tests.expectedPlaceholder')}
                    editable={!busy}
                  />
                  <Text style={[styles.hint, { color: palette.textMuted }]}>
                    {t('tests.expectedHint')}
                  </Text>
                </>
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
          label={editingId ? t('common.save') : t('tests.new')}
          onPress={save}
          loading={busy}
          disabled={!title.trim() || questions.length === 0}
          fullWidth={!isWide}
        />
        {editingId ? (
          <Button label={t('decks.startNew')} variant="ghost" onPress={reset} />
        ) : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  meta: { fontSize: 13 },
  hint: { fontSize: 13, lineHeight: 19 },
  section: { gap: spacing.md },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  savedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  stack: { flexDirection: 'column', alignItems: 'stretch' },
  grow: { flexGrow: 1, flexShrink: 1, flexBasis: 0 },
  savedTitle: { fontSize: 17, fontWeight: '700' },
  rowActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  questionHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  questionTitle: { fontSize: 16, fontWeight: '700' },
  remove: { fontSize: 13, fontWeight: '600' },
  optionRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  checkHit: { padding: spacing.xs },
  removeOption: { fontSize: 20, fontWeight: '800', paddingHorizontal: spacing.sm },
});
