import React from 'react';
import { StyleSheet, View } from 'react-native';

import type { ConditionInput } from '../../api/teaching';
import { useI18n } from '../../i18n';
import { getKind } from '../../steps/registry';
import type { ClassUnit, Lesson } from '../../types';
import { spacing } from '../../theme';
import OptionRow from '../OptionRow';
import SearchSelect from '../SearchSelect';

const idOf = (condition: ConditionInput) => condition.unit_id ?? condition.step_id!;

type Props = {
  /** What comes before (`earlier`); the last unit may be the step's own. */
  before: ClassUnit[];
  /** The unit it is in, which it cannot wait for as a whole. */
  ownUnit?: string | null;
  lessons: Record<string, Lesson[]>;
  value: ConditionInput[];
  onChange: (value: ConditionInput[]) => void;
  disabled?: boolean;
};

/** What a student has to finish before this opens: units and steps that come before it. */
export default function WaitsField({ before, ownUnit, lessons, value, onChange, disabled }: Props) {
  const { t, meaningLanguage: language } = useI18n();
  const steps = before.flatMap((unit) =>
    unit.items
      .filter((step) => getKind(step.kind)?.finishable(step))
      .map((step) => ({ step, unit, kind: getKind(step.kind)! })),
  );
  const options = [
    ...before
      .filter((unit) => unit.id !== ownUnit && unit.items.length > 0)
      .map((unit) => ({ value: unit.id, label: unit.title, hint: t('unlock.wholeUnit') })),
    ...steps.map(({ step, unit, kind }) => ({
      value: step.id,
      label: [kind.name(step, { t, language, lessons }), kind.detail(step, { t, language, lessons })]
        .filter(Boolean)
        .join(' · '),
      hint: unit.title,
    })),
  ];
  if (options.length === 0) return null;
  const units = new Set(before.map((unit) => unit.id));
  // Only homework can be handed in without being passed.
  const gradable = value.some((one) => {
    const kind = steps.find(({ step }) => step.id === one.step_id)?.kind;
    return one.unit_id !== null || Boolean(kind?.hasPassMark);
  });

  return (
    <View style={styles.field}>
      <SearchSelect
        label={t('unlock.after')}
        options={options}
        selected={value.map(idOf)}
        onChange={(ids) =>
          onChange(
            ids.map(
              (id) =>
                value.find((one) => idOf(one) === id) ?? {
                  unit_id: units.has(id) ? id : null,
                  step_id: units.has(id) ? null : id,
                  handed_in: value[0]?.handed_in ?? false,
                },
            ),
          )
        }
        placeholder={t('unlock.nothing')}
        searchPlaceholder={t('unlock.search')}
        noMatches={t('select.noMatches')}
        removeLabel={(label) => t('unlock.remove', { label })}
        disabled={disabled}
      />
      {gradable ? (
        <OptionRow<'passed' | 'handed_in'>
          size="sm"
          selected={value.some((one) => one.handed_in) ? 'handed_in' : 'passed'}
          onSelect={(how) => onChange(value.map((one) => ({ ...one, handed_in: how === 'handed_in' })))}
          choices={[
            { value: 'passed', label: t('unlock.passed') },
            { value: 'handed_in', label: t('unlock.handedIn') },
          ]}
        />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({ field: { gap: spacing.sm, width: '100%', maxWidth: 520 } });
