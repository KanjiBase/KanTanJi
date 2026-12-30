import React, { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import type { PlannedUnit, PlanRequest } from '../../api/teaching';
import { useI18n } from '../../i18n';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import OrderingFields, { useOrdering, type RangeDraft } from './OrderingFields';
import PlanFields, { NEW_PLAN, planOf } from './PlanFields';

type Props = {
  room: Classroom;
  decks: DeckMeta[];
  unplanned: string[];
  busy: boolean;
  onBuild: (plan: PlanRequest) => void;
  onCancel: () => void;
};

/** Many units at once, from the kanji of the class's range that are not planned yet, or of another deck. */
export default function BuildPlan({ room, decks, unplanned, busy, onBuild, onCancel }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [range, setRange] = useState<RangeDraft>({
    deck_id: room.ordering?.deck_id ?? null, first: room.first_character ?? '', last: room.last_character ?? '',
  });
  const [draft, setDraft] = useState(NEW_PLAN);
  const [units, setUnits] = useState<PlannedUnit[] | null>(null);
  useUnsavedChanges(draft !== NEW_PLAN && !busy);
  const ordering = useOrdering(range);
  const own = decks.some((deck) => deck.id === range.deck_id && deck.kind !== 'library');
  const plan = planOf(draft, ordering, range.deck_id === room.ordering?.deck_id && unplanned.length > 0 ? unplanned : undefined);

  return (
    <View style={[styles.box, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      <OrderingFields decks={decks} draft={range} onChange={setRange} range={ordering} disabled={busy} />
      {range.deck_id ? (
        <PlanFields draft={draft} onChange={setDraft} range={ordering} plan={plan} onPreview={setUnits} disabled={busy} />
      ) : null}
      {own && draft.opening !== 'now' ? <Banner>{t('curriculum.deckNotLocked')}</Banner> : null}
      <View style={styles.row}>
        <Button
          size="sm"
          label={units ? t('curriculum.buildCount', { count: units.length }) : t('curriculum.build')}
          loading={busy}
          disabled={!plan || !units?.length}
          onPress={() => onBuild(plan!)}
        />
        <Button size="sm" label={t('common.cancel')} variant="secondary" disabled={busy} onPress={onCancel} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.lg },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
