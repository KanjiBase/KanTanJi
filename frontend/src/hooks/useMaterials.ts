import { useCallback, useState } from 'react';

import { ApiError } from '../api/client';
import { openFile as openClassFile } from '../api/files';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { MARK_OP } from '../lib/curriculum';
import { useNavigation } from '../navigation/NavigationContext';
import { enqueue } from '../offline/outbox';
import type { MaterialDesk } from '../steps/materials';
import type { Step } from '../types';

/** Reading, opening and marking what a class was given to look at. */
export function useMaterials(): MaterialDesk & { error: string | null } {
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { requestSync } = useSync();
  const [error, setError] = useState<string | null>(null);

  const read = useCallback(
    ({ title, settings }: Step) => navigate('reader', { title: title || t('steps.reading'), text: settings.text ?? '' }),
    [navigate, t],
  );
  const openFile = useCallback(
    (step: Step) => {
      setError(null);
      if (step.file) {
        openClassFile(step.file.id).catch((err) =>
          setError(err instanceof ApiError ? err.message : t('common.unknownError')),
        );
      }
    },
    [t],
  );
  const mark = useCallback(
    (step: Step, done: boolean) => void enqueue(MARK_OP, { step_id: step.id, done }).then(requestSync),
    [requestSync],
  );
  return { read, openFile, mark, error };
}
