import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import type { BundleChoice } from '../lib/preferences';
import { radius, spacing, useTheme } from '../theme';
import type { Palette } from '../theme/palettes';
import Button from './Button';
import { CountChip } from './CountPicker';
import Dialog from './Dialog';
import ExerciseChip from './ExerciseChip';

/** The colour a kind of set is known by, so it is found without reading. */
export type TileTone = 'favourites' | 'tricky' | 'new' | 'draw';

const TONES: Record<TileTone, { icon: string; color: (palette: Palette) => string; soft: (palette: Palette) => string }> = {
  favourites: { icon: '★', color: (p) => p.warning, soft: (p) => p.warningSoft },
  tricky: { icon: '!', color: (p) => p.danger, soft: (p) => p.dangerSoft },
  new: { icon: '+', color: (p) => p.success, soft: (p) => p.successSoft },
  draw: { icon: '✎', color: (p) => p.primary, soft: (p) => p.primarySoft },
};

type Props = {
  title: string;
  hint: string;
  tone: TileTone;
  onStart: () => void;
  /** Left out where the exercise is not a choice. */
  choice?: BundleChoice;
  onChoice?: (choice: BundleChoice) => void;
  /** Whether that exercise has something to ask here; null when there is nothing to ask about at all. */
  canStart?: boolean | null;
  /** Why there is nothing to ask about at all (`canStart` null). */
  emptyReason?: string;
  /** How many it asks. */
  count?: number;
  onCount?: (count: number) => void;
  /** In its details, such as a way to the list behind it. */
  children?: React.ReactNode;
  testID?: string;
};

/**
 * A set to start with one tap on the tile, in the exercise last chosen for
 * it; two to a row on a phone. What it is, which exercise and how many sit
 * behind the ⓘ, out of the way.
 */
export default function PracticeTile({ title, hint, tone, onStart, choice, onChoice, canStart = true, emptyReason, count, onCount, children, testID }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [details, setDetails] = useState(false);
  const { icon, color, soft } = TONES[tone];
  const reason = canStart ? null : canStart === false ? t('practice.nothingThisWay') : emptyReason ?? t('practice.nothingThisWay');

  return (
    <View testID={testID} style={styles.cell}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${t('practice.go')}: ${title}`}
        accessibilityHint={reason ?? undefined}
        // Nothing to start: the tap says why instead.
        onPress={canStart ? onStart : () => setDetails(true)}
        style={({ pressed }) => [
          styles.tile,
          { borderColor: color(palette), backgroundColor: soft(palette), opacity: canStart ? (pressed ? 0.75 : 1) : 0.55 },
        ]}
      >
        <View style={[styles.icon, { backgroundColor: color(palette) }]}>
          <Text style={[styles.iconText, { color: palette.surface }]}>{icon}</Text>
        </View>
        <Text style={[styles.title, { color: palette.text }]} numberOfLines={2}>{title}</Text>
      </Pressable>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={t('practice.tileDetails', { name: title })}
        hitSlop={8}
        onPress={() => setDetails(true)}
        style={[styles.info, { borderColor: color(palette), backgroundColor: palette.surface }]}
      >
        <Text style={[styles.infoText, { color: color(palette) }]}>i</Text>
      </Pressable>
      <Dialog
        visible={details}
        title={title}
        onClose={() => setDetails(false)}
        footer={
          <>
            <Button variant="secondary" label={t('common.close')} onPress={() => setDetails(false)} />
            {canStart ? (
              <Button
                label={t('practice.go')}
                onPress={() => {
                  setDetails(false);
                  onStart();
                }}
              />
            ) : null}
          </>
        }
      >
        <Text style={[styles.hint, { color: palette.text }]}>{hint}</Text>
        {reason ? <Text style={[styles.reason, { color: palette.text }]}>{reason}</Text> : null}
        <View style={styles.actions}>
          {choice && onChoice ? <ExerciseChip choice={choice} onChange={onChoice} of={title} /> : null}
          {count && onCount ? <CountChip count={count} onChange={onCount} of={title} /> : null}
        </View>
        {children}
      </Dialog>
    </View>
  );
}

const styles = StyleSheet.create({
  // Two to a row however wide: the row's gap comes out of the other half.
  cell: { flexGrow: 1, flexBasis: '40%' },
  tile: {
    minHeight: 84,
    gap: spacing.sm,
    borderWidth: 1.5,
    borderRadius: radius.lg,
    padding: spacing.md,
    paddingRight: spacing.xxl,
  },
  icon: { width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center' },
  iconText: { fontSize: 16, fontWeight: '800', lineHeight: 20 },
  title: { fontSize: 15, lineHeight: 20, fontWeight: '700' },
  info: {
    position: 'absolute',
    top: spacing.sm,
    right: spacing.sm,
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  infoText: { fontSize: 13, fontWeight: '800', fontStyle: 'italic', lineHeight: 16 },
  hint: { fontSize: 15, lineHeight: 22 },
  reason: { fontSize: 15, lineHeight: 22, fontWeight: '600' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
});
