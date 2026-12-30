import React, { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import type { UnitInput } from '../../api/teaching';
import { useDeckDetail } from '../../hooks/useDeckDetail';
import { useI18n, type TranslationKey } from '../../i18n';
import { earlier, unitDraft, unitInput, unitProblem, type UnitDraft } from '../../lib/curriculum';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { charactersOf } from '../../offline/generators';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, ClassUnit, Lesson } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import TextField from '../TextField';
import CharacterField from './CharacterField';
import OpeningPicker from './OpeningPicker';
import WaitsField from './WaitsField';

type Props = {
  room: Classroom;
  /** Null for a new unit, at the end. */
  unit: ClassUnit | null;
  units: ClassUnit[];
  unplanned: string[];
  lessons: Record<string, Lesson[]>;
  busy: boolean;
  onSave: (unit: UnitInput) => void;
  onCancel: () => void;
};

/** A unit itself: its title, the kanji it is about and when it opens. */
export default function UnitEditor({ room, unit, units, unplanned, lessons, busy, onSave, onCancel }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [opened] = useState(() => unitDraft(unit));
  const [draft, setDraft] = useState<UnitDraft>(opened);
  const [problem, setProblem] = useState<TranslationKey | null>(null);
  useUnsavedChanges(JSON.stringify(draft) !== JSON.stringify(opened) && !busy);
  const deck = useDeckDetail(room.ordering?.deck_id ?? null);
  const order = useMemo(() => (deck ? charactersOf(deck) : []), [deck]);
  const change = (fields: Partial<UnitDraft>) => {
    setProblem(null);
    setDraft((current) => ({ ...current, ...fields }));
  };
  const save = () => {
    const found = unitProblem(draft);
    setProblem(found);
    if (!found) onSave(unitInput(draft));
  };

  return (
    <View style={[styles.box, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      <View style={styles.narrow}>
        <TextField
          label={t('curriculum.unitTitle')}
          value={draft.title}
          onChangeText={(title) => change({ title })}
          placeholder={t('curriculum.unitTitlePlaceholder')}
          maxLength={128}
          editable={!busy}
        />
      </View>
      {order.length > 0 ? (
        <CharacterField
          order={order}
          value={draft.characters}
          onChange={(characters) => change({ characters })}
          shortcuts={
            unplanned.length > 0 ? [{ label: t('characters.next', { count: Math.min(10, unplanned.length) }), characters: unplanned.slice(0, 10) }] : []
          }
        />
      ) : null}
      <OpeningPicker
        opening={draft.opening}
        opensAt={draft.opens_at}
        onOpening={(opening) => change({ opening })}
        onOpensAt={(opens_at) => change({ opens_at })}
        dateLabel={t('curriculum.opensAt')}
        disabled={busy}
      />
      <WaitsField
        before={earlier(units, unit?.id ?? null)}
        lessons={lessons}
        value={draft.after}
        onChange={(after) => change({ after })}
        disabled={busy}
      />
      {problem ? <Banner tone="error">{t(problem)}</Banner> : null}
      <View style={styles.row}>
        <Button size="sm" label={t('common.save')} loading={busy} onPress={save} />
        <Button size="sm" label={t('common.cancel')} variant="secondary" disabled={busy} onPress={onCancel} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.md },
  narrow: { width: '100%', maxWidth: 420 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
