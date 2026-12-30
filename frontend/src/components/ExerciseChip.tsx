import React, { useState } from 'react';
import { Pressable, StyleSheet, Text } from 'react-native';

import { exercisesFor } from '../exercises/registry';
import { useI18n } from '../i18n';
import type { BundleChoice } from '../lib/preferences';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import Dialog from './Dialog';
import ExerciseList from './ExerciseList';

type Props = { choice: BundleChoice; onChange: (choice: BundleChoice) => void; /** Of what, for screen readers. */ of: string };

/** The exercise a set is practised in, and another one a tap away. */
export default function ExerciseChip({ choice, onChange, of }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const exercises = exercisesFor(choice.mode);
  const mode = exercises.length === 1 ? exercises[0].key : null;
  const name = t(exercises.length === 1 ? exercises[0].labelKey : 'practice.modeCards');

  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={t('practice.exerciseOf', { set: of, exercise: name })}
        onPress={() => setOpen(true)}
        style={({ hovered }: any) => [
          styles.chip,
          { borderColor: hovered ? palette.primary : palette.border, backgroundColor: palette.surface },
        ]}
      >
        <Text style={[styles.label, { color: palette.text }]} numberOfLines={1}>{name}</Text>
        <Text style={{ color: palette.textMuted }}>▾</Text>
      </Pressable>
      <Dialog
        visible={open}
        title={t('practice.exerciseTitle')}
        subtitle={of}
        onClose={() => setOpen(false)}
        footer={<Button label={t('common.done')} onPress={() => setOpen(false)} />}
      >
        <ExerciseList
          mixed
          chosen={[mode]}
          onChoose={(next) => onChange({ ...choice, mode: next })}
          options={choice.options ?? {}}
          onOptions={(options) => onChange({ ...choice, options })}
        />
      </Dialog>
    </>
  );
}

const styles = StyleSheet.create({
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    maxWidth: '100%',
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  label: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
});
