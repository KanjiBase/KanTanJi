import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { previewPlan, type PlannedUnit, type PlanRequest } from '../../api/teaching';
import { EXERCISES } from '../../exercises/registry';
import { useI18n } from '../../i18n';
import { spanOf } from '../../lib/characters';
import { dayWhen, deviceTimeZone, parseWhen, weekdayNames } from '../../lib/when';
import { radius, spacing, useTheme } from '../../theme';
import type { UnitOpening } from '../../types';
import Banner from '../Banner';
import OptionRow from '../OptionRow';
import TextField from '../TextField';
import OpeningPicker from './OpeningPicker';
import type { useOrdering } from './OrderingFields';

/** How a range becomes units, as it is typed. */
export type PlanDraft = {
  pace: 'lessons' | 'characters' | null;
  size: string;
  opening: UnitOpening;
  first_at: string;
  weekdays: number[];
  exercises: string[];
  readable: boolean;
  /** What the homework of each unit, and each test, is called; null for none. */
  homework: string | null;
  test: string | null;
  test_every: string;
};

export const NEW_PLAN: PlanDraft = {
  pace: null, size: '', opening: 'at', first_at: '', weekdays: [],
  exercises: ['tango_to_imi', 'tango_to_reading'], readable: true, homework: null, test: null, test_every: '',
};

type Range = ReturnType<typeof useOrdering>;

/** The request a draft comes to; null while something is missing. */
export function planOf(draft: PlanDraft, range: Range, only?: string[]): PlanRequest | null {
  const pace = draft.pace ?? (range.hasLessons ? 'lessons' : 'characters');
  const size = draft.size.trim() ? Number(draft.size) : pace === 'lessons' ? 1 : 10;
  const first_at = draft.opening === 'at' ? parseWhen(draft.first_at) : null;
  if (!range.input?.deck_id || !Number.isInteger(size) || size < 1 || size > 500) return null;
  if (draft.opening === 'at' && first_at === null) return null;
  return {
    ...range.input,
    deck_id: range.input.deck_id,
    characters: only ?? null,
    pace,
    size,
    opening: draft.opening,
    first_at,
    weekdays: draft.opening === 'at' ? draft.weekdays : [],
    time_zone: deviceTimeZone(),
    exercises: draft.exercises,
    readable: draft.readable,
    // Both are made of the unit's exercises.
    homework: draft.exercises.length > 0 ? draft.homework : null,
    test: draft.exercises.length > 0 ? draft.test : null,
    test_every: Number(draft.test_every) || 4,
  };
}

function Chips<V extends string | number>({ choices, selected, onChange }: {
  choices: { value: V; label: string }[];
  selected: V[];
  onChange: (selected: V[]) => void;
}) {
  const { palette } = useTheme();
  return (
    <View style={styles.row}>
      {choices.map(({ value, label }) => {
        const active = selected.includes(value);
        return (
          <Pressable
            key={value}
            accessibilityRole="checkbox"
            aria-checked={active}
            accessibilityLabel={label}
            onPress={() => onChange(active ? selected.filter((one) => one !== value) : [...selected, value])}
            style={[
              styles.chip,
              {
                backgroundColor: active ? palette.primarySoft : palette.surface,
                borderColor: active ? palette.primary : palette.border,
              },
            ]}
          >
            <Text style={[styles.chipText, { color: palette.text }]}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

type Props = {
  draft: PlanDraft;
  onChange: (draft: PlanDraft) => void;
  range: Range;
  plan: PlanRequest | null;
  /** What the preview came to; null while there is none. */
  onPreview: (units: PlannedUnit[] | null) => void;
  disabled?: boolean;
};

/** How fast to go through a range and what each unit gets, with the units it comes to. */
export default function PlanFields({ draft, onChange, range, plan, onPreview, disabled }: Props) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();
  const [units, setUnits] = useState<PlannedUnit[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = (fields: Partial<PlanDraft>) => onChange({ ...draft, ...fields });
  const pace = draft.pace ?? (range.hasLessons ? 'lessons' : 'characters');

  const wanted = JSON.stringify(plan);
  useEffect(() => {
    const show = (next: PlannedUnit[] | null, problem: string | null = null) => {
      setUnits(next);
      setError(problem);
      onPreview(next);
    };
    if (wanted === 'null') {
      show(null);
      return;
    }
    const controller = new AbortController();
    // Not for every key pressed.
    const timer = setTimeout(() => {
      previewPlan(JSON.parse(wanted), meaningLanguage, controller.signal)
        .then((answer) => show(answer.units))
        .catch((err) => {
          if (controller.signal.aborted) return;
          show(null, err instanceof ApiError ? err.message : t('common.unknownError'));
        });
    }, 300);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wanted, meaningLanguage]);

  return (
    <View style={styles.form}>
      <View style={styles.field}>
        <Text style={[styles.label, { color: palette.textMuted }]}>{t('planning.pace')}</Text>
        <View style={styles.paceRow}>
          {range.hasLessons ? (
            <OptionRow<'lessons' | 'characters'>
              size="sm"
              selected={pace}
              onSelect={(next) => set({ pace: next, size: '' })}
              choices={[
                { value: 'lessons', label: t('planning.byLessons') },
                { value: 'characters', label: t('planning.byCharacters') },
              ]}
            />
          ) : null}
          <View style={styles.size}>
            <TextField
              label={t(pace === 'lessons' ? 'planning.lessonsEach' : 'planning.charactersEach')}
              value={draft.size}
              onChangeText={(size) => set({ size })}
              placeholder={pace === 'lessons' ? '1' : '10'}
              keyboardType="number-pad"
              maxLength={3}
              editable={!disabled}
            />
          </View>
        </View>
      </View>
      <OpeningPicker
        opening={draft.opening}
        opensAt={draft.first_at}
        onOpening={(opening) => set({ opening })}
        onOpensAt={(first_at) => set({ first_at })}
        dateLabel={t('curriculum.firstOpensAt')}
        disabled={disabled}
      />
      {draft.opening === 'at' ? (
        <View style={styles.field}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('curriculum.weekdays')}</Text>
          <Chips
            choices={weekdayNames(language).map((label, value) => ({ value, label }))}
            selected={draft.weekdays}
            onChange={(weekdays) => set({ weekdays })}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('curriculum.weekdaysHint')}</Text>
        </View>
      ) : null}
      <View style={styles.field}>
        <Text style={[styles.label, { color: palette.textMuted }]}>{t('planning.exercises')}</Text>
        <Chips
          choices={EXERCISES.filter((one) => one.offline).map((one) => ({ value: one.key, label: t(one.labelKey) }))}
          selected={draft.exercises}
          onChange={(exercises) => set({ exercises })}
        />
        {draft.exercises.length > 0 ? (
          <OptionRow<'readable' | 'all'>
            size="sm"
            selected={draft.readable ? 'readable' : 'all'}
            onSelect={(words) => set({ readable: words === 'readable' })}
            choices={[
              { value: 'readable', label: t('steps.wordsReadable') },
              { value: 'all', label: t('steps.wordsAll') },
            ]}
          />
        ) : null}
      </View>
      {draft.exercises.length > 0 ? (
        <View style={styles.field}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('planning.work')}</Text>
          <Chips<'homework' | 'test'>
            choices={[
              { value: 'homework', label: t('planning.homework') },
              { value: 'test', label: t('planning.test') },
            ]}
            selected={[...(draft.homework ? ['homework' as const] : []), ...(draft.test ? ['test' as const] : [])]}
            onChange={(work) =>
              set({
                homework: work.includes('homework') ? t('steps.homework') : null,
                test: work.includes('test') ? t('steps.test') : null,
              })
            }
          />
          {draft.homework ? <Text style={[styles.hint, { color: palette.textMuted }]}>{t('planning.homeworkHint')}</Text> : null}
          {draft.test ? (
            <View style={styles.size}>
              <TextField
                label={t('planning.testEvery')}
                value={draft.test_every}
                onChangeText={(typed) => set({ test_every: typed.replace(/\D/g, '') })}
                placeholder="4"
                keyboardType="number-pad"
                maxLength={2}
                editable={!disabled}
              />
            </View>
          ) : null}
        </View>
      ) : null}
      {error ? <Banner tone="error">{error}</Banner> : null}
      {units ? (
        <View style={[styles.preview, { borderColor: palette.border }]}>
          <Text style={[styles.chipText, { color: palette.text }]}>{t('planning.units', { count: units.length })}</Text>
          {units.map((unit, index) =>
            index < 6 || index === units.length - 1 ? (
              <Text key={index} style={[styles.hint, { color: palette.textMuted }]}>
                {[
                  unit.title,
                  unit.opens_at ? dayWhen(unit.opens_at, language) : null,
                  spanOf(unit.characters, range.order),
                ].filter(Boolean).join(' · ')}
              </Text>
            ) : index === 6 ? (
              <Text key={index} style={[styles.hint, { color: palette.textMuted }]}>…</Text>
            ) : null,
          )}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  hint: { fontSize: 14, lineHeight: 20 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  paceRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: spacing.md },
  size: { width: 200 },
  chip: { borderWidth: 1, borderRadius: radius.pill, paddingVertical: spacing.xs, paddingHorizontal: spacing.md },
  chipText: { fontSize: 14, fontWeight: '600' },
  preview: { borderLeftWidth: 2, paddingLeft: spacing.md, gap: 2 },
});
