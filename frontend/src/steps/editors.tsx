import React from 'react';
import { StyleSheet, View } from 'react-native';

import SearchSelect from '../components/SearchSelect';
import Button from '../components/Button';
import OptionRow from '../components/OptionRow';
import TextField from '../components/TextField';
import WordChoiceField from '../components/classes/WordChoiceField';
import { EXERCISES, getExercise } from '../exercises/registry';
import { useI18n } from '../i18n';
import { spacing } from '../theme';
import type { ClassUnit, DeckMeta } from '../types';
import type { StepDraft } from './base';

/** Homework or a test of the class that is in no unit yet. */
export type Work = { kind: string; id: string; title: string };

export type EditorProps = {
  draft: StepDraft;
  onChange: (fields: Partial<StepDraft>) => void;
  /** The decks a class can study. */
  decks: DeckMeta[];
  /** The unit it is in. */
  unit: ClassUnit;
  work: Work[];
  /** Opens the page homework or a test is written on. */
  onWrite: (kind: string, id: string | null) => void;
  disabled: boolean;
};

const ANY = 'any';

function ExerciseEditor({ draft, onChange, decks, unit, disabled }: EditorProps) {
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
          ...EXERCISES.filter((one) => one.offline).map((one) => ({ value: one.key, label: t(one.labelKey) })),
          { value: ANY, label: t('steps.anyExercise') },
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
          onChange({ deck_id, settings: { ...settings, lesson_keys: null, characters: null, word_ids: null, labels: null, readable_to: null } })
        }
        value={settings}
        onChange={(chosen) => set(chosen)}
        shortcuts={unit.characters?.length ? [{ label: t('characters.ofUnit'), characters: unit.characters }] : []}
      />
      <View style={styles.short}>
        <TextField
          label={t('steps.questionCount')}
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
    </>
  );
}

/** Homework and tests are written on their own page; one already set can be put here. */
function workEditor(kind: 'homework' | 'test', column: 'assignment_id' | 'test_id') {
  return function WorkEditor({ draft, onChange, work, onWrite, disabled }: EditorProps) {
    const { t } = useI18n();
    const own = draft[column];
    const placeable = work.filter((one) => one.kind === kind);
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
  note: NoteEditor,
  homework: workEditor('homework', 'assignment_id'),
  test: workEditor('test', 'test_id'),
};

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  narrow: { width: '100%', maxWidth: 420 },
  short: { width: 200 },
});
