import React, { useEffect, useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { exercisesFor } from '../../exercises/registry';
import { useDeal } from '../../hooks/useDeal';
import { usePreference } from '../../hooks/usePreference';
import { useStartSet } from '../../hooks/useStartSet';
import { useI18n } from '../../i18n';
import { pickSet } from '../../lib/practiceSet';
import { MOST_PRACTISED } from '../../lib/statsFilter';
import type { Deal, Library } from '../../lib/today';
import { spacing, useTheme } from '../../theme';
import Button from '../Button';
import Card from '../Card';
import ExerciseChip from '../ExerciseChip';

/** Practise what the page lists as going wrong, in an exercise of one's choice. */
export default function PractiseThese({ items }: { /** Named as `refOf` does. */ items: string[] }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const read = useDeal();
  const startSet = useStartSet();
  const [bundles, saveBundles] = usePreference('bundles');
  const [deal, setDeal] = useState<(Deal & Library) | null>(null);

  useEffect(() => {
    if (!read) return;
    let cancelled = false;
    void read(MOST_PRACTISED).then((next) => {
      if (!cancelled) setDeal(next);
    });
    return () => {
      cancelled = true;
    };
  }, [read]);

  const choice = bundles?.problems ?? {};
  const { mode } = choice;
  //-- As many as will be asked: a word's deck may not be on the device, and
  //-- a kanji and its word can come to one question.
  const count = useMemo(
    () => (deal ? pickSet('items', exercisesFor(mode), deal, items).length : null),
    [deal, mode, items],
  );
  if (items.length === 0 || count === null || bundles === undefined) return null;

  return (
    <Card>
      <View style={styles.row} testID="practise-these">
        <Button
          label={t('stats.practiseThese', { count })}
          disabled={count === 0}
          onPress={() => startSet({ set: 'items', items, size: MOST_PRACTISED, choice })}
        />
        <ExerciseChip
          choice={choice}
          onChange={(problems) => saveBundles({ ...bundles, problems })}
          of={t('stats.tabProblems')}
        />
        {count === 0 ? <Text style={{ color: palette.text }}>{t('practice.nothingThisWay')}</Text> : null}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
});
