import React, { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { spacing } from '../../theme';
import type { Classroom } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import ClassLanguage from '../ClassLanguage';
import ConfirmDialog from '../ConfirmDialog';
import Dialog from '../Dialog';

type Props = {
  room: Classroom;
  teacher: boolean;
  onChanged: () => Promise<void>;
  onCopy: () => void;
};

/** What is rarely done with a class: its language, copying it, putting it away, leaving or deleting it. */
export default function ClassSettings({ room, teacher, onChanged, onCopy }: Props) {
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      await onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      // Said in the dialog, which a delete that failed had closed.
      setOpen(true);
    }
  };

  return (
    <>
      <Button
        size="sm"
        variant="ghost"
        label={t('classes.settings')}
        disabled={!isOnline}
        onPress={() => {
          setError(null);
          setOpen(true);
        }}
      />
      <Dialog visible={open} title={room.name} onClose={() => setOpen(false)}>
        {error ? <Banner tone="error">{error}</Banner> : null}
        {teacher ? (
          <ClassLanguage
            selected={room.meaning_language ?? null}
            onSelect={(code) => void run(() => teaching.updateClassroom(room.id, { meaning_language: code }))}
          />
        ) : null}
        <View style={styles.actions}>
          {teacher ? (
            <Button
              label={t('copy.action')}
              variant="secondary"
              onPress={() => {
                setOpen(false);
                onCopy();
              }}
            />
          ) : null}
          {teacher ? (
            <Button
              label={room.archived ? t('classes.unarchive') : t('classes.archive')}
              variant="secondary"
              onPress={() => void run(() => teaching.updateClassroom(room.id, { archived: !room.archived }))}
            />
          ) : null}
          <Button
            label={teacher ? t('common.delete') : t('classes.leave')}
            variant="danger"
            onPress={() => {
              setOpen(false);
              setConfirming(true);
            }}
          />
        </View>
      </Dialog>
      <ConfirmDialog
        visible={confirming}
        title={teacher ? t('classes.deleteTitle') : t('classes.leave')}
        message={teacher ? t('classes.deleteConfirm') : t('classes.leaveConfirm')}
        confirmLabel={teacher ? t('common.delete') : t('classes.leave')}
        destructive
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          void run(() => (teacher ? teaching.deleteClassroom(room.id) : teaching.leaveClassroom(room.id)));
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
