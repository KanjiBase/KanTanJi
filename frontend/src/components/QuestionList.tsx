import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { QuestionDraft } from '../api/teaching';
import { useI18n } from '../i18n';
import { answerOf, blankQuestion, isUnfinished } from '../lib/questions';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import Checkbox from './Checkbox';
import TextField from './TextField';
import TypedAnswerFields from './TypedAnswerFields';

type Props = {
  questions: QuestionDraft[];
  onChange: (questions: QuestionDraft[]) => void;
  disabled: boolean;
  /** More ways to add questions, after the buttons for writing one. */
  children?: React.ReactNode;
};

/** The questions of a paper, a line each; the one being written is open under its line. */
export default function QuestionList({ questions, onChange, disabled, children }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState<number | null>(null);
  const patch = (index: number, fields: Partial<QuestionDraft>) =>
    onChange(questions.map((one, at) => (at === index ? { ...one, ...fields } : one)));
  const add = (type: 'choice' | 'text') => {
    setOpen(questions.length);
    onChange([...questions, blankQuestion(type)]);
  };
  const remove = (index: number) => {
    setOpen(null);
    onChange(questions.filter((_, at) => at !== index));
  };

  return (
    <View style={styles.list}>
      {questions.map((question, index) => {
        const expanded = open === index;
        const name = t('tests.question', { index: index + 1 });
        return (
          <View key={index} style={[styles.question, { borderColor: palette.border }]}>
            <View style={styles.line}>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${t('common.edit')}: ${name}`}
                accessibilityState={{ expanded }}
                onPress={() => setOpen(expanded ? null : index)}
                style={({ hovered }: any) => [styles.head, hovered && { backgroundColor: palette.surfaceAlt }]}
              >
                <Text style={[styles.number, { color: palette.textMuted }]}>{index + 1}.</Text>
                <Text style={[styles.prompt, { color: palette.text }]} numberOfLines={1}>{question.prompt || name}</Text>
                <Text
                  style={[styles.answer, { color: isUnfinished(question) ? palette.warning : palette.textMuted }]}
                  numberOfLines={1}
                >
                  {isUnfinished(question) ? t('tests.unfinished') : answerOf(question)}
                </Text>
              </Pressable>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${t('tests.removeQuestion')}: ${index + 1}`}
                disabled={disabled}
                onPress={() => remove(index)}
                style={styles.remove}
              >
                <Text style={[styles.cross, { color: palette.danger }]}>×</Text>
              </Pressable>
            </View>
            {expanded ? <QuestionFields question={question} onChange={(fields) => patch(index, fields)} disabled={disabled} /> : null}
          </View>
        );
      })}
      <View style={styles.row}>
        <Button size="sm" variant="secondary" label={t('tests.addChoice')} disabled={disabled} onPress={() => add('choice')} />
        <Button size="sm" variant="secondary" label={t('tests.addText')} disabled={disabled} onPress={() => add('text')} />
        {children}
      </View>
    </View>
  );
}

type FieldsProps = { question: QuestionDraft; onChange: (fields: Partial<QuestionDraft>) => void; disabled: boolean };

function QuestionFields({ question, onChange, disabled }: FieldsProps) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const patchOption = (index: number, fields: Partial<QuestionDraft['options'][number]>) =>
    onChange({
      options: question.options.map((option, at) =>
        at === index
          ? { ...option, ...fields }
          : // Exactly one option is correct, so marking one clears the rest.
            fields.is_correct
            ? { ...option, is_correct: false }
            : option,
      ),
    });

  return (
    <View style={styles.form}>
      <TextField
        label={t('tests.prompt')}
        value={question.prompt}
        onChangeText={(prompt) => onChange({ prompt })}
        placeholder={t('tests.promptPlaceholder')}
        editable={!disabled}
      />
      <TextField
        label={t('tests.promptNote', { optional: t('common.optional') })}
        value={question.prompt_note}
        onChangeText={(prompt_note) => onChange({ prompt_note })}
        placeholder={t('tests.promptNotePlaceholder')}
        editable={!disabled}
      />
      {question.answer_type === 'text' ? (
        <TypedAnswerFields question={question} onChange={onChange} busy={disabled} />
      ) : (
        <View style={styles.options}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('tests.options')}</Text>
          {question.options.map((option, index) => (
            <View key={index} style={styles.option}>
              <View style={styles.optionRow}>
                <Pressable
                  accessibilityRole="radio"
                  accessibilityState={{ selected: option.is_correct }}
                  accessibilityLabel={t('tests.markCorrect')}
                  onPress={() => patchOption(index, { is_correct: true })}
                  style={styles.checkHit}
                >
                  <Checkbox state={option.is_correct ? 'checked' : 'unchecked'} size={20} />
                </Pressable>
                <View style={styles.grow}>
                  <TextField
                    label=""
                    value={option.text}
                    onChangeText={(text) => patchOption(index, { text })}
                    placeholder={t('tests.optionPlaceholder')}
                    editable={!disabled}
                  />
                </View>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={`${t('common.delete')}: ${option.text || index + 1}`}
                  onPress={() => onChange({ options: question.options.filter((_, at) => at !== index) })}
                  style={styles.remove}
                >
                  <Text style={[styles.cross, { color: palette.danger }]}>×</Text>
                </Pressable>
              </View>
              {/* A note typed before the option was marked right is kept, in case it is unmarked again. */}
              {option.is_correct ? null : (
                <View style={styles.optionNote}>
                  <TextField
                    label=""
                    value={option.note}
                    onChangeText={(note) => patchOption(index, { note })}
                    placeholder={t('tests.optionNotePlaceholder')}
                    accessibilityLabel={t('tests.optionNoteLabel')}
                    maxLength={500}
                    editable={!disabled}
                  />
                </View>
              )}
            </View>
          ))}
          <View style={styles.row}>
            <Button
              size="sm"
              label={t('tests.addOption')}
              variant="ghost"
              onPress={() => onChange({ options: [...question.options, { text: '', is_correct: false, note: '' }] })}
            />
          </View>
        </View>
      )}
      <View style={styles.short}>
        <TextField
          label={t('tests.pointsLabel')}
          value={String(question.points)}
          onChangeText={(value) => onChange({ points: Math.max(0.5, Number(value) || 1) })}
          keyboardType="numeric"
          editable={!disabled}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.xs },
  question: { borderBottomWidth: 1, paddingBottom: spacing.xs },
  line: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  head: {
    flex: 1, minWidth: 0, flexDirection: 'row', alignItems: 'baseline', gap: spacing.sm,
    paddingVertical: spacing.xs + 2, paddingHorizontal: spacing.xs, borderRadius: radius.sm,
  },
  number: { fontSize: 13, minWidth: 22 },
  prompt: { fontSize: 15, fontWeight: '600', flexShrink: 1 },
  answer: { fontSize: 13, flexShrink: 1 },
  remove: { paddingHorizontal: spacing.sm },
  cross: { fontSize: 20, fontWeight: '700' },
  form: { gap: spacing.md, paddingVertical: spacing.sm, paddingLeft: spacing.lg },
  options: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  option: { gap: spacing.xs },
  optionRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  // Under the option's text: past the tick box, short of the remove button.
  optionNote: { marginLeft: 20 + spacing.xs * 2 + spacing.sm, marginRight: 30 + spacing.sm },
  checkHit: { padding: spacing.xs },
  grow: { flexGrow: 1, flexShrink: 1 },
  short: { width: 120 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
