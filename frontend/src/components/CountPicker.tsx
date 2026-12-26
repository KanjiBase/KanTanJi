import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { clampCount, MAX_SET } from '../lib/practicePlan';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import Dialog from './Dialog';
import OptionRow from './OptionRow';
import TextField from './TextField';

const USUAL = [5, 10, 20, 50, 100];

type Props = { count: number; onChange: (count: number) => void };

/** How many: a usual number with a tap, or any typed. */
export default function CountPicker({ count, onChange }: Props) {
  const { t } = useI18n();
  const [typed, setTyped] = useState(String(count));
  // Not while an own number is being typed: it is the same one then.
  useEffect(() => setTyped((now) => (Number(now) === count ? now : String(count))), [count]);
  return (
    <View style={styles.picker}>
      <OptionRow
        size="sm"
        choices={USUAL.map((one) => ({ value: String(one), label: String(one) }))}
        selected={String(count)}
        onSelect={(value) => onChange(Number(value))}
      />
      <View style={styles.own}>
        <TextField
          label={t('practice.ownCount', { max: MAX_SET })}
          value={typed}
          onChangeText={(text) => {
            const digits = text.replace(/\D/g, '');
            setTyped(digits);
            if (digits) onChange(clampCount(Number(digits)));
          }}
          onBlur={() => setTyped(String(count))}
          inputMode="numeric"
          maxLength={3}
        />
      </View>
    </View>
  );
}

/** How many a set has, and another number a tap away. */
export function CountChip({ count, onChange, of }: Props & { /** Of what, for screen readers. */ of: string }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={t('practice.countOf', { set: of, count })}
        onPress={() => setOpen(true)}
        style={[styles.chip, { borderColor: palette.border, backgroundColor: palette.surface }]}
      >
        <Text style={[styles.label, { color: palette.text }]}>{t('practice.count', { count })}</Text>
        <Text style={{ color: palette.textMuted }}>▾</Text>
      </Pressable>
      <Dialog
        visible={open}
        title={t('practice.howMany')}
        subtitle={of}
        onClose={() => setOpen(false)}
        footer={<Button label={t('common.done')} onPress={() => setOpen(false)} />}
      >
        <CountPicker count={count} onChange={onChange} />
      </Dialog>
    </>
  );
}

const styles = StyleSheet.create({
  picker: { gap: spacing.md },
  own: { maxWidth: 240 },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  label: { fontSize: 14, fontWeight: '600' },
});
