import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { useDeckLessons } from '../../hooks/useDeckLessons';
import { useI18n } from '../../i18n';
import { withMarks } from '../../lib/curriculum';
import { cachedCurriculum } from '../../offline/cache';
import { pending, type OutboxOp } from '../../offline/outbox';
import { useTheme } from '../../theme';
import type { ClassUnit, Classroom, Curriculum } from '../../types';
import Banner from '../Banner';
import Following from './Following';
import OwnDecks from './OwnDecks';
import Planning from './Planning';

type Props = {
  room: Classroom;
  /** Whether it is yours to change. */
  teacher: boolean;
  /** Something about the class changed on the server. */
  onChanged: () => Promise<void>;
};

/**
 * What the class goes through and when: its units in order, each opening by
 * itself. A student works from here; the unit the class is at is open on the
 * page, the others can be looked into once they have opened.
 */
export default function CurriculumTab({ room, teacher, onChanged }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const { version } = useSync();
  const [curriculum, setCurriculum] = useState<Curriculum | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void cachedCurriculum(room.id).then((saved) => {
      if (!cancelled && saved) setCurriculum((current) => current ?? saved);
    });
    return () => {
      cancelled = true;
    };
  }, [room.id]);
  // Read again with the class itself, which is when a unit has opened too.
  const reading = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    reading.current = controller;
    teaching
      .fetchCurriculum(room.id, controller.signal)
      .then((fresh) => {
        if (controller.signal.aborted) return;
        setCurriculum(fresh);
        setError(null);
      })
      .catch((err) => {
        if (controller.signal.aborted || err?.name === 'AbortError') return;
        if (err instanceof ApiError && err.isNetworkError) return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      });
    return () => controller.abort();
  }, [room, version, t]);

  // A read still on its way is from before the change.
  const changed = (next: Curriculum) => {
    reading.current?.abort();
    setCurriculum(next);
  };

  // The unit the class is at is open until closed, others once opened.
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  const expansion = (unit: ClassUnit) => ({
    expanded: toggled[unit.id] ?? unit.is_current,
    onToggle: () => setToggled((all) => ({ ...all, [unit.id]: !(all[unit.id] ?? unit.is_current) })),
  });
  // Shown as marked before the server knows.
  const [waiting, setWaiting] = useState<OutboxOp[]>([]);
  useEffect(() => {
    let cancelled = false;
    void pending().then((ops) => (cancelled ? undefined : setWaiting(ops)));
    return () => {
      cancelled = true;
    };
  }, [version]);
  const units = curriculum ? withMarks(curriculum, waiting).units : [];
  // The class's own ordering first, by which the units' kanji are told.
  const { lessons } = useDeckLessons([
    ...(room.ordering ? [room.ordering.deck_id] : []),
    ...units.flatMap((unit) => unit.items.flatMap((step) => step.deck_id ?? [])),
  ]);

  return (
    <>
      {error ? <Banner tone="error">{error}</Banner> : null}
      {curriculum === null ? (
        !isOnline ? (
          <Banner>{t('classes.needsConnection')}</Banner>
        ) : error ? null : (
          <ActivityIndicator color={palette.primary} />
        )
      ) : teacher ? (
        <Planning
          room={room}
          units={units}
          unplanned={curriculum.unplanned ?? []}
          lessons={lessons}
          expansion={expansion}
          onPlan={changed}
          onChanged={onChanged}
        />
      ) : (
        <Following room={room} units={units} lessons={lessons} expansion={expansion} />
      )}
      {teacher ? null : <OwnDecks room={room} />}
    </>
  );
}

export type PlanViewProps = {
  room: Classroom;
  units: ClassUnit[];
  lessons: ReturnType<typeof useDeckLessons>['lessons'];
  expansion: (unit: ClassUnit) => { expanded: boolean; onToggle: () => void };
};
