import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import type { StepKind, StepPlace } from '../../steps/base';
import { STEP_KINDS } from '../../steps/registry';
import { radius, spacing, useTheme } from '../../theme';
import Button from '../Button';
import StepIcon from '../StepIcon';

type Props = { place: StepPlace; onPick: (kind: StepKind) => void; onCancel?: () => void };

/** What can be added there, each with a line saying what it is. */
export default function KindPicker({ place, onPick, onCancel }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={[styles.kinds, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      {STEP_KINDS.filter((kind) => kind.places.includes(place)).map((kind) => (
        <Pressable
          key={kind.key}
          accessibilityRole="button"
          accessibilityLabel={t(kind.labelKey)}
          onPress={() => onPick(kind)}
          style={({ hovered }: any) => [styles.kind, hovered && { backgroundColor: palette.surfaceAlt }]}
        >
          <StepIcon name={kind.key} color={palette.primary} />
          <View style={styles.text}>
            <Text style={[styles.name, { color: palette.text }]}>{t(kind.labelKey)}</Text>
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t(kind.hintKey)}</Text>
          </View>
        </Pressable>
      ))}
      {onCancel ? (
        <View style={styles.row}>
          <Button size="sm" variant="ghost" label={t('common.cancel')} onPress={onCancel} />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  kinds: { width: '100%', maxWidth: 520, borderWidth: 1, borderRadius: radius.md, padding: spacing.sm, gap: 2 },
  kind: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, padding: spacing.sm, borderRadius: radius.sm },
  text: { flex: 1, minWidth: 0 },
  name: { fontSize: 15, fontWeight: '600' },
  hint: { fontSize: 13, lineHeight: 18 },
  row: { flexDirection: 'row' },
});
