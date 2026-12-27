import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useLearning } from '../../hooks/useLearning';
import { useResponsive } from '../../hooks/useResponsive';
import { useI18n } from '../../i18n';
import { titleOf } from '../../lib/languages';
import { spacing, useTheme } from '../../theme';
import type { Classroom, PublicClass } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Dialog from '../Dialog';
import TaskCard, { Badge, TaskGrid, gridItem } from '../TaskCard';

type Props = {
  /** A class just joined, to turn to. */
  onEnrolled: (room: Classroom) => void;
  /** Enter one already joined. */
  onEnter: (id: string) => void;
};

/**
 * The class of every course, for anyone to join without a teacher or a code.
 * The one of the learner's own order comes first. Joining one that follows
 * another order says first what that means.
 */
export default function PublicClasses({ onEnrolled, onEnter }: Props) {
  const { t, language } = useI18n();
  const { palette } = useTheme();
  const { isWide } = useResponsive();
  const { isOnline } = useNetwork();
  const { learning } = useLearning();
  const [offered, setOffered] = useState<PublicClass[] | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [asking, setAsking] = useState<PublicClass | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    if (!isOnline) return;
    const controller = new AbortController();
    teaching
      .listPublicClasses(controller.signal)
      .then(setOffered)
      .catch((err) => {
        if (!controller.signal.aborted) setFailed(err instanceof ApiError ? err.message : t('common.unknownError'));
      });
    return () => controller.abort();
  }, [isOnline, t]);

  const mine = learning?.order?.deck_id ?? null;
  const ownOrder = (room: PublicClass) => Boolean(mine && room.ordering?.deck_id === mine);
  const differs = (room: PublicClass) => Boolean(mine && room.ordering && room.ordering.deck_id !== mine);

  const enrol = async (room: PublicClass) => {
    setAsking(null);
    setFailed(null);
    setBusy(room.id);
    try {
      onEnrolled(await teaching.enrolInPublicClass(room.id));
    } catch (err) {
      setFailed(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(null);
    }
  };

  if (!isOnline) return null;
  const shown = [...(offered ?? [])].sort((a, b) => Number(ownOrder(b)) - Number(ownOrder(a)));
  return (
    <View style={styles.section}>
      <Text accessibilityRole="header" style={[styles.heading, { color: palette.text }]}>
        {t('public.title')}
      </Text>
      <Text style={[styles.hint, { color: palette.textMuted }]}>{t('public.hint')}</Text>
      {failed ? <Banner tone="error">{failed}</Banner> : null}
      {offered?.length === 0 ? <Banner>{t('public.none')}</Banner> : null}
      <TaskGrid wide={isWide}>
        {shown.map((room) => (
          <TaskCard
            key={room.id}
            style={isWide ? gridItem : undefined}
            title={room.name}
            badges={
              <>
                {ownOrder(room) ? <Badge tone="primary" label={t('public.yourOrder')} /> : null}
                {room.joined ? <Badge tone="muted" label={t('public.joined')} /> : null}
              </>
            }
            actions={
              room.joined ? (
                <Button size="sm" variant="secondary" label={t('classes.enter')} onPress={() => onEnter(room.id)} />
              ) : (
                <Button
                  size="sm"
                  label={t('public.enrol')}
                  accessibilityLabel={t('public.enrolNamed', { name: room.name })}
                  loading={busy === room.id}
                  disabled={busy !== null}
                  onPress={() => (differs(room) ? setAsking(room) : void enrol(room))}
                />
              )
            }
          >
            <TaskCard.Meta>{t('public.units', { count: room.unit_count })}</TaskCard.Meta>
            <TaskCard.Meta>{t('public.learners', { count: room.member_count })}</TaskCard.Meta>
          </TaskCard>
        ))}
      </TaskGrid>

      <Dialog
        visible={asking !== null}
        title={t('public.otherOrderTitle')}
        onClose={() => setAsking(null)}
        footer={
          <>
            <Button label={t('common.cancel')} variant="secondary" onPress={() => setAsking(null)} style={styles.action} />
            <Button
              label={t('public.enrolAnyway')}
              onPress={() => (asking ? void enrol(asking) : undefined)}
              style={styles.action}
            />
          </>
        }
      >
        {asking?.ordering ? (
          <OrderDifference course={titleOf(asking.ordering, language)} />
        ) : null}
      </Dialog>
    </View>
  );
}

/** What following a class of another order means for the learner's own. */
export function OrderDifference({ course }: { course: string }) {
  const { t } = useI18n();
  const { palette } = useTheme();
  return (
    <View style={styles.difference}>
      <Text style={{ color: palette.text }}>{t('public.otherOrderNew', { course })}</Text>
      <Text style={{ color: palette.text }}>{t('public.otherOrderKnown')}</Text>
      <Text style={{ color: palette.text }}>{t('public.otherOrderBack')}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.sm, marginTop: spacing.lg },
  heading: { fontSize: 18, fontWeight: '700' },
  hint: { fontSize: 14 },
  action: { flexGrow: 1, flexBasis: 120 },
  difference: { gap: spacing.sm },
});
