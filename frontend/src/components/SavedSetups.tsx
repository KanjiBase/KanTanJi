import React, { useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { useSetups } from '../hooks/useSetups';
import { useStartPlan } from '../hooks/useStartPlan';
import { useI18n } from '../i18n';
import { askable, exercisesOf, mostQuestions } from '../lib/practicePlan';
import type { SavedSetup } from '../lib/preferences';
import type { Library } from '../lib/today';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import ConfirmDialog from './ConfirmDialog';
import Dialog from './Dialog';

type Props = { setups: ReturnType<typeof useSetups>; library: Library; onEdit: (setup: SavedSetup) => void };

/** The practices saved under a name, each a tap from starting. */
export default function SavedSetups({ setups, library, onEdit }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const startPlan = useStartPlan();
  const [managing, setManaging] = useState<SavedSetup | null>(null);
  const [removing, setRemoving] = useState<SavedSetup | null>(null);
  const listed = setups.setups ?? [];
  const most = useMemo(
    () => new Map(listed.map((one) => [one.id, mostQuestions(one.setup, askable(one.setup, library, library.language))])),
    [listed, library],
  );
  if (listed.length === 0) return null;

  return (
    <View style={styles.section} testID="setups">
      <Text accessibilityRole="header" style={[styles.heading, { color: palette.text }]}>{t('setups.title')}</Text>
      <View style={styles.tiles}>
        {listed.map((one) => {
          const count = Math.min(one.setup.count, most.get(one.id) ?? 0);
          return (
            <View key={one.id} testID={`setup-${one.name}`} style={[styles.tile, { borderColor: palette.border, backgroundColor: palette.surface }]}>
              <View>
                <Text style={[styles.name, { color: palette.text }]}>{one.name}</Text>
                <Text style={[styles.hint, { color: palette.textMuted }]}>
                  {exercisesOf(one.setup).map((exercise) => t(exercise.labelKey)).join(' + ')}
                </Text>
                <Text style={[styles.hint, { color: count ? palette.textMuted : palette.text }]}>
                  {count ? t('practice.count', { count }) : t('setups.nothing')}
                </Text>
              </View>
              <View style={styles.row}>
                {/* Nothing to ask: the line above says so, and Edit is the way out. */}
                {count ? (
                  <Button
                    size="sm"
                    label={t('today.start')}
                    accessibilityLabel={`${t('today.start')}: ${one.name}`}
                    onPress={() => startPlan(one.setup)}
                  />
                ) : null}
                <Button size="sm" variant="ghost" label={t('common.edit')} accessibilityLabel={`${t('common.edit')}: ${one.name}`} onPress={() => setManaging(one)} />
              </View>
            </View>
          );
        })}
      </View>

      <Dialog visible={managing !== null} title={managing?.name ?? ''} onClose={() => setManaging(null)}>
        <Button
          variant="secondary"
          label={t('setups.change')}
          onPress={() => {
            if (managing) onEdit(managing);
            setManaging(null);
          }}
        />
        <Button
          variant="secondary"
          label={t('setups.raise')}
          disabled={listed[0]?.id === managing?.id}
          onPress={() => {
            if (managing) setups.raise(managing.id);
            setManaging(null);
          }}
        />
        <Button
          variant="danger"
          label={t('common.delete')}
          onPress={() => {
            setRemoving(managing);
            setManaging(null);
          }}
        />
      </Dialog>
      <ConfirmDialog
        visible={removing !== null}
        title={t('setups.deleteTitle')}
        message={t('setups.deleteHint', { name: removing?.name ?? '' })}
        confirmLabel={t('common.delete')}
        destructive
        onCancel={() => setRemoving(null)}
        onConfirm={() => {
          if (removing) setups.remove(removing.id);
          setRemoving(null);
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
  heading: { fontSize: 20, fontWeight: '700' },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  tile: {
    flexGrow: 1,
    flexShrink: 0,
    flexBasis: 240,
    maxWidth: '100%',
    justifyContent: 'space-between',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.lg,
    padding: spacing.lg,
  },
  name: { fontSize: 17, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
});
