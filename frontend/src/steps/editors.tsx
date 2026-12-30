import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { drawQuestions } from '../api/teaching';
import Banner from '../components/Banner';
import LanguagePicker from '../components/LanguagePicker';
import QuestionList from '../components/QuestionList';
import SearchSelect from '../components/SearchSelect';
import SittingFields from '../components/SittingFields';
import Button from '../components/Button';
import Checkbox from '../components/Checkbox';
import OptionRow from '../components/OptionRow';
import TextField from '../components/TextField';
import WordChoiceField from '../components/classes/WordChoiceField';
import { CLASS_EXERCISES, EXERCISES, getExercise } from '../exercises/registry';
import { useDeckDetail } from '../hooks/useDeckDetail';
import { useI18n } from '../i18n';
import { canPickFiles } from '../lib/filePicker';
import { sizeOf } from '../lib/files';
import { defaultLanguages, homeworkWords } from '../lib/homeworkLanguage';
import { languageName } from '../lib/languages';
import { releaseProblem } from '../lib/questions';
import { spacing, useTheme } from '../theme';
import type { ClassFile, Classroom, DeckMeta } from '../types';
import { chosen, type About, type StepDraft, type StepPlace } from './base';
import { exercise as exerciseStep } from './exercise';

/** Homework or a test that can be put there. */
export type Work = { kind: string; id: string; title: string };

export type EditorProps = {
  draft: StepDraft;
  onChange: (fields: Partial<StepDraft>) => void;
  /** The decks a class can study. */
  decks: DeckMeta[];
  /** What it is a step of. */
  place: StepPlace;
  /** What new exercises there are about. */
  about: About;
  /** The classes it is for, whose languages homework follows. */
  classes: Classroom[];
  work: Work[];
  /** The class's files. */
  files: ClassFile[];
  /** Lets the teacher choose a file and adds it to the class; null when they did not, or it was refused. */
  onUpload: () => Promise<ClassFile | null>;
  /** Opens the page homework or a test is written on. */
  onWrite: (kind: string, id: string | null) => void;
  disabled: boolean;
};

const ANY = 'any';

type FieldsProps = Pick<EditorProps, 'draft' | 'onChange' | 'decks' | 'place' | 'about' | 'disabled'>;

function ExerciseFields({ draft, onChange, decks, place, about, disabled }: FieldsProps) {
  const { t } = useI18n();
  const { settings } = draft;
  const exercise = settings.mode ? getExercise(settings.mode) : undefined;
  const set = (fields: StepDraft['settings']) => onChange({ settings: { ...settings, ...fields } });

  return (
    <>
      <OptionRow<string>
        size="sm"
        selected={settings.mode ?? ANY}
        onSelect={(mode) => set({ mode: mode === ANY ? null : mode, options: {} })}
        choices={[
          ...(place === 'unit' ? CLASS_EXERCISES : EXERCISES.filter((one) => one.homework)).map((one) => ({ value: one.key, label: t(one.labelKey) })),
          ...(place === 'unit' ? [{ value: ANY, label: t('steps.anyExercise') }] : []),
        ]}
      />
      {exercise?.options.map((option) => (
        <OptionRow<'off' | 'on'>
          key={option.key}
          size="sm"
          selected={settings.options?.[option.key] ? 'on' : 'off'}
          onSelect={(value) => set({ options: { ...settings.options, [option.key]: value === 'on' } })}
          choices={[
            { value: 'off', label: t(option.offKey) },
            { value: 'on', label: t(option.onKey) },
          ]}
        />
      ))}
      <WordChoiceField
        decks={decks}
        deckId={draft.deck_id}
        onDeck={(deck_id) =>
          onChange({ deck_id, settings: { ...settings, lesson_keys: null, characters: null, word_ids: null, labels: null, readable_to: null, meaning_languages: null } })
        }
        value={settings}
        onChange={(chosen) => set(chosen)}
        shortcuts={about.settings.characters?.length ? [{ label: t('characters.ofUnit'), characters: about.settings.characters }] : []}
      />
      <View style={styles.short}>
        <TextField
          label={t(place === 'test' ? 'steps.questionsToDraw' : 'steps.questionCount')}
          value={settings.question_count ? String(settings.question_count) : ''}
          onChangeText={(typed) => set({ question_count: Math.min(100, Number(typed.replace(/\D/g, ''))) || null })}
          placeholder="10"
          keyboardType="number-pad"
          maxLength={3}
          editable={!disabled}
        />
      </View>
    </>
  );
}

/** In homework the students choose the language of the meanings, among those the teacher allows. */
function ExerciseEditor(props: EditorProps) {
  const { draft, onChange, place, classes } = props;
  const { settings } = draft;
  const { palette } = useTheme();
  const { t } = useI18n();
  const deck = useDeckDetail(place === 'homework' ? draft.deck_id : null);
  const languages = deck?.languages ?? [];
  const picked = languages.filter((code) => settings.meaning_languages?.includes(code));
  const allowed = picked.length > 0 ? picked : defaultLanguages(classes, languages);
  const asked = allowed.map((language) => ({ language, ...homeworkWords(deck!, settings, language) }));
  const tooFew = asked.find((one) => !one.canStart);
  return (
    <>
      <ExerciseFields {...props} />
      {languages.length > 0 ? (
        <View style={styles.field}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('homework.allowedLanguages')}</Text>
          <LanguagePicker
            languages={languages}
            selected={allowed}
            onChange={(meaning_languages) => onChange({ settings: { ...settings, meaning_languages } })}
          />
          <Text style={[styles.hint, { color: tooFew ? palette.danger : palette.textMuted }]}>
            {tooFew
              ? t('homework.nothingInLanguage', { language: languageName(tooFew.language, t) })
              : t('homework.languagesHint', {
                  words: asked.map((one) => `${languageName(one.language, t)} ${one.total - one.missing}`).join(', '),
                })}
          </Text>
        </View>
      ) : null}
    </>
  );
}

/** Own questions, written by hand or drawn from a deck and then changed at will. */
function QuestionsEditor({ draft, onChange, decks, place, about, classes, disabled }: EditorProps) {
  const { t } = useI18n();
  const { settings, questions = [] } = draft;
  const { deck_id = null, ...exercise } = settings.drawn_from ?? {};
  const [drawing, setDrawing] = useState(settings.drawn_from !== undefined && questions.length === 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const deck = useDeckDetail(drawing ? deck_id : null);
  const languages = deck?.languages ?? [];
  const language = exercise.meaning_languages?.[0] ?? defaultLanguages(classes, languages)[0];

  const draw = async (replacing: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const chosenWords = chosen({ ...exercise, meaning_languages: language ? [language] : null });
      const drawn = await drawQuestions(deck_id!, chosenWords);
      onChange({ questions: [...(replacing ? [] : questions), ...drawn.questions] });
      setDrawing(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const off = disabled || busy;

  return (
    <>
      <TextField
        label={t('steps.titleOptional', { optional: t('common.optional') })}
        value={draft.title}
        onChangeText={(title) => onChange({ title })}
        maxLength={128}
        editable={!off}
      />
      {drawing ? (
        <View style={styles.field}>
          <ExerciseFields
            draft={{ ...draft, deck_id, settings: exercise }}
            onChange={(fields) =>
              onChange({ settings: { ...settings, drawn_from: { ...exercise, ...fields.settings, deck_id: fields.deck_id === undefined ? deck_id : fields.deck_id } } })
            }
            decks={decks}
            place="test"
            about={about}
            disabled={off}
          />
          {languages.length > 1 ? (
            <OptionRow<string>
              size="sm"
              selected={language}
              onSelect={(code) =>
                onChange({ settings: { ...settings, drawn_from: { ...exercise, deck_id, meaning_languages: [code] } } })
              }
              choices={languages.map((code) => ({ value: code, label: languageName(code, t) }))}
            />
          ) : null}
          {error ? <Banner tone="error">{error}</Banner> : null}
          <View style={styles.row}>
            <Button size="sm" label={t('steps.draw')} loading={busy} disabled={off || !deck_id} onPress={() => void draw(false)} />
            {questions.length > 0 ? (
              <Button size="sm" variant="secondary" label={t('steps.drawInstead')} disabled={off || !deck_id} onPress={() => void draw(true)} />
            ) : null}
            <Button size="sm" variant="ghost" label={t('common.cancel')} disabled={off} onPress={() => setDrawing(false)} />
          </View>
        </View>
      ) : (
        <QuestionList questions={questions} onChange={(next) => onChange({ questions: next })} disabled={off}>
          <Button
            size="sm"
            variant="secondary"
            label={t(deck_id && questions.length > 0 ? 'steps.drawAgain' : 'steps.drawFromDeck')}
            disabled={off}
            onPress={() => {
              if (!deck_id) onChange({ settings: { ...settings, drawn_from: exerciseStep.start!('test', about).settings!.drawn_from } });
              setDrawing(true);
            }}
          />
        </QuestionList>
      )}
      {place === 'homework' ? (
        <SittingFields
          value={settings}
          onChange={(rules) => onChange({ settings: { ...settings, ...rules } })}
          problem={releaseProblem(settings.results_shown ?? 'after_submit', settings.max_attempts, true)}
          disabled={off}
        />
      ) : null}
    </>
  );
}

/** Whether students say themselves when they are done with it. */
function MarkField({ draft, onChange, disabled }: Pick<EditorProps, 'draft' | 'onChange' | 'disabled'>) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const mark = Boolean(draft.settings.mark);
  return (
    <Pressable
      accessibilityRole="checkbox"
      aria-checked={mark}
      accessibilityLabel={t('steps.markAsked')}
      disabled={disabled}
      onPress={() => onChange({ settings: { ...draft.settings, mark: !mark } })}
      style={styles.check}
    >
      <Checkbox state={mark ? 'checked' : 'unchecked'} />
      <Text style={[styles.checkText, { color: palette.text }]}>{t('steps.markAsked')}</Text>
    </Pressable>
  );
}

function ReadingEditor({ draft, onChange, disabled }: EditorProps) {
  const { t } = useI18n();
  return (
    <>
      <TextField
        label={t('steps.titleOptional', { optional: t('common.optional') })}
        value={draft.title}
        onChangeText={(title) => onChange({ title })}
        maxLength={128}
        editable={!disabled}
      />
      <TextField
        label={t('steps.readingText')}
        value={draft.settings.text ?? ''}
        onChangeText={(text) => onChange({ settings: { ...draft.settings, text } })}
        placeholder={t('reader.placeholder')}
        multiline
        numberOfLines={8}
        maxLength={5000}
        editable={!disabled}
      />
      <MarkField draft={draft} onChange={onChange} disabled={disabled} />
    </>
  );
}

function FileEditor({ draft, onChange, files, onUpload, disabled }: EditorProps) {
  const { t } = useI18n();
  const upload = async () => {
    const added = await onUpload();
    if (added) onChange({ file_id: added.id });
  };
  return (
    <>
      <View style={styles.row}>
        <View style={styles.narrow}>
          <SearchSelect
            label={t('steps.file')}
            multiple={false}
            options={files.map((file) => ({ value: file.id, label: file.name, hint: sizeOf(file.size) }))}
            selected={draft.file_id ? [draft.file_id] : []}
            onChange={([file_id]) => onChange({ file_id: file_id ?? null })}
            placeholder={t(files.length > 0 ? 'files.choose' : 'files.noneTeacher')}
            searchPlaceholder={t('files.search')}
            noMatches={t('select.noMatches')}
            disabled={disabled || files.length === 0}
          />
        </View>
        {canPickFiles ? (
          <Button size="sm" variant="secondary" label={t('files.upload')} disabled={disabled} onPress={() => void upload()} />
        ) : null}
      </View>
      <TextField
        label={t('steps.titleOptional', { optional: t('common.optional') })}
        value={draft.title}
        onChangeText={(title) => onChange({ title })}
        maxLength={128}
        editable={!disabled}
      />
      <TextField
        label={t('steps.fileText', { optional: t('common.optional') })}
        value={draft.settings.text ?? ''}
        onChangeText={(text) => onChange({ settings: { ...draft.settings, text } })}
        maxLength={2000}
        editable={!disabled}
      />
      <MarkField draft={draft} onChange={onChange} disabled={disabled} />
    </>
  );
}

function NoteEditor({ draft, onChange, disabled }: EditorProps) {
  const { t } = useI18n();
  const set = (fields: StepDraft['settings']) => onChange({ settings: { ...draft.settings, ...fields } });
  return (
    <>
      <TextField
        label={t('curriculum.noteTitle')}
        value={draft.title}
        onChangeText={(title) => onChange({ title })}
        maxLength={128}
        editable={!disabled}
      />
      <TextField
        label={t('curriculum.noteText')}
        value={draft.settings.text ?? ''}
        onChangeText={(text) => set({ text })}
        placeholder={t('curriculum.noteTextPlaceholder')}
        multiline
        numberOfLines={3}
        maxLength={10_000}
        editable={!disabled}
      />
      <TextField
        label={t('curriculum.noteLink')}
        value={draft.settings.url ?? ''}
        onChangeText={(url) => set({ url })}
        placeholder="https://"
        autoCapitalize="none"
        autoCorrect={false}
        maxLength={2048}
        editable={!disabled}
      />
      <MarkField draft={draft} onChange={onChange} disabled={disabled} />
    </>
  );
}

/** Homework and tests are written on their own page; one already set can be put here. */
function workEditor(kind: 'homework' | 'test', column: 'assignment_id' | 'test_id') {
  return function WorkEditor({ draft, onChange, place, work, onWrite, disabled }: EditorProps) {
    const { t } = useI18n();
    const own = draft[column];
    const placeable = work.filter((one) => one.kind === kind);
    if (place === 'homework') {
      return (
        <View style={styles.narrow}>
          <SearchSelect
            label={t('steps.test')}
            multiple={false}
            options={placeable.map((one) => ({ value: one.id, label: one.title }))}
            selected={own ? [own] : []}
            onChange={([id]) => onChange({ [column]: id ?? null })}
            placeholder={t(placeable.length > 0 ? 'select.chooseTest' : 'tests.none')}
            searchPlaceholder={t('select.searchTests')}
            noMatches={t('select.noMatches')}
            disabled={disabled}
          />
        </View>
      );
    }
    if (own) {
      return (
        <View style={styles.row}>
          <Button
            size="sm"
            variant="secondary"
            label={t(kind === 'homework' ? 'homework.edit' : 'tests.edit')}
            disabled={disabled}
            onPress={() => onWrite(kind, own)}
          />
        </View>
      );
    }
    return (
      <>
        <View style={styles.row}>
          <Button
            size="sm"
            label={t(kind === 'homework' ? 'homework.new' : 'tests.new')}
            disabled={disabled}
            onPress={() => onWrite(kind, null)}
          />
        </View>
        {placeable.length > 0 ? (
          <View style={styles.narrow}>
            <SearchSelect
              label={t('steps.workAlreadySet')}
              multiple={false}
              options={placeable.map((one) => ({ value: one.id, label: one.title }))}
              selected={[]}
              onChange={([id]) => onChange({ [column]: id ?? null })}
              placeholder={t('curriculum.addWorkPlaceholder')}
              searchPlaceholder={t('curriculum.addWorkSearch')}
              noMatches={t('select.noMatches')}
              disabled={disabled}
            />
          </View>
        ) : null}
      </>
    );
  };
}

/** How each kind of step is written; the keys are `registry.ts`'s. */
export const EDITORS: Record<string, React.ComponentType<EditorProps>> = {
  exercise: ExerciseEditor,
  questions: QuestionsEditor,
  reading: ReadingEditor,
  file: FileEditor,
  note: NoteEditor,
  homework: workEditor('homework', 'assignment_id'),
  test: workEditor('test', 'test_id'),
};

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: spacing.sm },
  narrow: { width: '100%', maxWidth: 420 },
  short: { width: 200 },
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  hint: { fontSize: 13, lineHeight: 19 },
  check: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  checkText: { fontSize: 15, flexShrink: 1 },
});
