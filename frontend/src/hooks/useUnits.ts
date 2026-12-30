import { useEffect, useState } from 'react';

import * as teaching from '../api/teaching';
import { isWaiting, type WorkRef } from '../lib/curriculum';
import type { ClassUnit, Curriculum } from '../types';

/**
 * Where homework or a test being edited stands in its classes' curricula: the
 * unit it is new in, while that unit's class is still chosen, and whether it
 * waits for a date (`isWaiting`).
 */
export function useUnits(classIds: string[], work: WorkRef): { unit: ClassUnit | null; waiting: boolean; failed: boolean } {
  const [curricula, setCurricula] = useState<Curriculum[]>([]);
  const [failed, setFailed] = useState(false);
  const wanted = [...classIds].sort().join('\t');
  useEffect(() => {
    if (!wanted) return;
    const controller = new AbortController();
    // Without them the form only asks for a deadline that may not be needed yet.
    void Promise.allSettled(wanted.split('\t').map((id) => teaching.fetchCurriculum(id, controller.signal))).then(
      (answers) => {
        if (controller.signal.aborted) return;
        setFailed(answers.some((answer) => answer.status === 'rejected'));
        setCurricula(answers.flatMap((answer) => (answer.status === 'fulfilled' ? [answer.value] : [])));
      },
    );
    return () => controller.abort();
  }, [wanted]);

  const chosen = curricula.filter((curriculum) => classIds.includes(curriculum.classroom_id));
  const unit = chosen.flatMap((curriculum) => curriculum.units).find((item) => item.id === work.unitId) ?? null;
  return { unit, waiting: isWaiting(chosen, classIds, work), failed };
}
