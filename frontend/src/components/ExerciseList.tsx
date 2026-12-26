import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { ExerciseOptions } from '../exercises/base';
import { EXERCISES, getExercise } from '../exercises/registry';
import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import Checkbox from './Checkbox';
import OptionRow from './OptionRow';

/** Those the learner can start. */
export const OFFERED = EXERCISES.filter((exercise) => exercise.offline);

type Props = {
  /** Those chosen; null is the cards by turns, offered with `mixed`. */
  chosen: readonly (string | null)[];
  onChoose: (key: string | null) => void;
  mixed?: boolean;
  /** Several can be chosen, not only one. */
  several?: boolean;
  /** The exercises' switches; each takes only its own. */
  options: ExerciseOptions;
  onOptions: (options: ExerciseOptions) => void;
};

/** The exercises, one to a line as the hints are what tells them apart, and the switches of those chosen. */
export default function ExerciseList({ chosen, onChoose, mixed = false, several = false, options, onOptions }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const rows = [
    ...(mixed ? [{ key: null, labelKey: 'practice.modeCards', hintKey: 'practice.modeCardsHint' } as const] : []),
    ...OFFERED,
  ];

  const switches = chosen.flatMap((key) => (key && getExercise(key)?.options) || []);

  return (
    <>
      <View style={styles.list} accessibilityRole={several ? undefined : 'radiogroup'}>
        {rows.map((item) => {
          const active = chosen.includes(item.key);
          return (
            <Pressable
              key={item.key ?? 'mixed'}
              accessibilityRole={several ? 'checkbox' : 'radio'}
              aria-checked={active}
              onPress={() => onChoose(item.key)}
              style={({ hovered }: any) => [
                styles.row,
                {
                  backgroundColor: active ? palette.primarySoft : palette.surface,
                  borderColor: active ? palette.primary : hovered ? palette.textMuted : palette.border,
                },
              ]}
            >
              <Checkbox state={active ? 'checked' : 'unchecked'} size={20} />
              <View style={styles.text}>
                <Text style={[styles.title, { color: palette.text }]}>{t(item.labelKey)}</Text>
                <Text style={[styles.hint, { color: palette.textMuted }]}>{t(item.hintKey)}</Text>
              </View>
            </Pressable>
          );
        })}
      </View>
      {[...new Map(switches.map((option) => [option.key, option])).values()].map((option) => (
        <View key={option.key} style={styles.option}>
          <OptionRow<'off' | 'on'>
            selected={options[option.key] ? 'on' : 'off'}
            onSelect={(value) => onOptions({ ...options, [option.key]: value === 'on' })}
            choices={[
              { value: 'off', label: t(option.offKey) },
              { value: 'on', label: t(option.onKey) },
            ]}
          />
          <Text style={[styles.hint, { color: palette.textMuted }]}>
            {t(options[option.key] ? option.onHintKey : option.offHintKey)}
          </Text>
        </View>
      ))}
    </>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.sm },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  text: { flex: 1, gap: 2 },
  title: { fontSize: 16, fontWeight: '700' },
  hint: { fontSize: 13, lineHeight: 19 },
  option: { gap: spacing.xs },
});
