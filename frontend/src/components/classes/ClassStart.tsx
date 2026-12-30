import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import type { Classroom, ClassUnit } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Dialog from '../Dialog';

type Props = {
  room: Classroom;
  /** Asked right after joining: where to start is the first thing to settle. */
  asking?: boolean;
  onChanged: () => void | Promise<void>;
  onClosed?: () => void;
};

/**
 * Where a learner starts in a public class, and a way to change it. What comes
 * before counts as known: it opens without its checkpoints and only comes back
 * in reviews.
 */
export default function ClassStart({ room, asking = false, onChanged, onClosed }: Props) {
  const { t } = useI18n();
  const { palette } = useTheme();
  const { isOnline } = useNetwork();
  const [open, setOpen] = useState(asking);
  const [units, setUnits] = useState<ClassUnit[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => setOpen(asking), [asking]);
  useEffect(() => {
    if (!open || units) return;
    const controller = new AbortController();
    teaching
      .fetchCurriculum(room.id, controller.signal)
      .then((curriculum) => setUnits(curriculum.units))
      .catch((err) => {
        if (!controller.signal.aborted) setFailed(err instanceof ApiError ? err.message : t('common.unknownError'));
      });
    return () => controller.abort();
  }, [open, units, room.id, t]);

  const close = () => {
    setOpen(false);
    onClosed?.();
  };
  const choose = async (unitId: string | null) => {
    setBusy(true);
    setFailed(null);
    try {
      await teaching.setClassStart(room.id, { unit_id: unitId });
      await onChanged();
      close();
    } catch (err) {
      setFailed(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.row}>
      <Text style={[styles.where, { color: palette.textMuted }]}>
        {room.start_unit_id ? t('public.startsLater') : t('public.startsFirst')}
      </Text>
      <Button size="sm" variant="ghost" label={t('public.changeStart')} disabled={!isOnline} onPress={() => setOpen(true)} />
      <Dialog
        visible={open}
        title={t('public.startTitle')}
        subtitle={t('public.startHint')}
        onClose={close}
        footer={<Button label={t('common.close')} variant="secondary" onPress={close} style={styles.action} />}
      >
        {failed ? <Banner tone="error">{failed}</Banner> : null}
        <View style={styles.units}>
          {(units ?? []).map((unit, index) => {
            const chosen = room.start_unit_id ? unit.id === room.start_unit_id : index === 0;
            return (
              <Button
                key={unit.id}
                size="sm"
                variant={chosen ? 'primary' : 'secondary'}
                label={unit.title}
                accessibilityLabel={t('public.startAt', { title: unit.title })}
                disabled={busy}
                onPress={() => void choose(index === 0 ? null : unit.id)}
              />
            );
          })}
        </View>
      </Dialog>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  where: { fontSize: 14 },
  units: { gap: spacing.xs },
  action: { flexGrow: 1, flexBasis: 120 },
});
