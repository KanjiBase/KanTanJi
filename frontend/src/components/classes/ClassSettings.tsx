import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { spacing, useTheme } from '../../theme';
import type { Classroom } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import ClassLanguage from '../ClassLanguage';
import ConfirmDialog from '../ConfirmDialog';
import TextField from '../TextField';

type Props = {
  room: Classroom;
  teacher: boolean;
  onChanged: () => Promise<void>;
  onCopy: () => void;
};

/** What a class is and what is rarely done with it; for a student, who sees their results and leaving. */
export default function ClassSettings({ room, teacher, onChanged, onCopy }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const [name, setName] = useState(room.name);
  const [description, setDescription] = useState(room.description);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const changed = teacher && (name.trim() !== room.name || description.trim() !== room.description);
  useUnsavedChanges(changed);

  const run = async (action: () => Promise<unknown>, done?: string) => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await action();
      await onChanged();
      if (done) setNotice(done);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const locked = !isOnline || busy;

  return (
    <View style={styles.page}>
      {!isOnline ? <Banner>{t('classes.editNeedsConnection')}</Banner> : null}
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {teacher ? (
        <>
          <TextField
            label={t('classes.className')}
            value={name}
            onChangeText={setName}
            maxLength={96}
            editable={!locked}
          />
          <TextField
            label={t('classes.description', { optional: t('common.optional') })}
            value={description}
            onChangeText={setDescription}
            multiline
            editable={!locked}
          />
          <View style={styles.row}>
            <Button
              size="sm"
              label={t('common.save')}
              disabled={locked || !changed || !name.trim()}
              onPress={() =>
                void run(
                  () =>
                    teaching.updateClassroom(room.id, { name: name.trim(), description: description.trim() }),
                  t('classes.saved'),
                )
              }
            />
          </View>
          <ClassLanguage
            selected={room.meaning_language ?? null}
            onSelect={(code) => void run(() => teaching.updateClassroom(room.id, { meaning_language: code }))}
          />
          {room.join_code ? (
            <View style={styles.row}>
              <Text style={[styles.text, { color: palette.text }]}>
                {t('classes.joinCode')}: <Text style={styles.code}>{room.join_code}</Text>
              </Text>
              <Button
                size="sm"
                variant="ghost"
                label={t('classes.newCode')}
                disabled={locked}
                onPress={() =>
                  void run(
                    () => teaching.updateClassroom(room.id, { regenerate_code: true }),
                    t('classes.newCodeWarning'),
                  )
                }
              />
            </View>
          ) : null}
        </>
      ) : (
        <>
          {room.description ? <Text style={[styles.text, { color: palette.text }]}>{room.description}</Text> : null}
          <Text style={[styles.text, { color: palette.textMuted }]}>{t('stats.studentNotice')}</Text>
        </>
      )}

      <View style={[styles.row, styles.last, { borderColor: palette.border }]}>
        {teacher ? (
          <>
            <Button size="sm" variant="secondary" label={t('copy.action')} disabled={locked} onPress={onCopy} />
            <Button
              size="sm"
              variant="secondary"
              label={room.archived ? t('classes.unarchive') : t('classes.archive')}
              disabled={locked}
              onPress={() => void run(() => teaching.updateClassroom(room.id, { archived: !room.archived }))}
            />
          </>
        ) : null}
        <Button
          size="sm"
          variant="danger"
          label={teacher ? t('common.delete') : t('classes.leave')}
          disabled={locked}
          onPress={() => setConfirming(true)}
        />
      </View>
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
    </View>
  );
}

const styles = StyleSheet.create({
  page: { gap: spacing.lg, maxWidth: 640 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  last: { borderTopWidth: 1, paddingTop: spacing.lg },
  text: { fontSize: 15, lineHeight: 22 },
  code: { fontWeight: '800', letterSpacing: 2 },
});
