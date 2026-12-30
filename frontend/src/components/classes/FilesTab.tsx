import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as filesApi from '../../api/files';
import { useNetwork } from '../../context/NetworkContext';
import { useSync } from '../../context/SyncContext';
import { useI18n } from '../../i18n';
import { canPickFiles, pickFile } from '../../lib/filePicker';
import { HANDOUT_TYPES, sizeOf } from '../../lib/files';
import { wrappingText } from '../../lib/layout';
import { spacing, useTheme } from '../../theme';
import type { ClassFile, ClassFiles, Classroom } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import ConfirmDialog from '../ConfirmDialog';
import StepIcon from '../StepIcon';
import TextField from '../TextField';

type Props = { room: Classroom; teacher: boolean; onChanged: () => Promise<void> };

/** The files of a class: a teacher's to upload and tidy, a student's to open. */
export default function FilesTab({ room, teacher, onChanged }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const { version } = useSync();
  const [listed, setListed] = useState<ClassFiles | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState<ClassFile | null>(null);
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(null);
  const failed = (err: unknown) => setError(err instanceof ApiError ? err.message : t('common.unknownError'));

  useEffect(() => {
    if (!isOnline) return;
    const controller = new AbortController();
    filesApi
      .listFiles(room.id, controller.signal)
      .then(setListed)
      .catch((err) => {
        if (!controller.signal.aborted) failed(err);
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room.id, isOnline, version]);

  const run = async (action: () => Promise<ClassFiles>) => {
    setError(null);
    setBusy(true);
    try {
      setListed(await action());
      await onChanged();
      return true;
    } catch (err) {
      failed(err);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const rename = async ({ id, name }: { id: string; name: string }) => {
    if (await run(() => filesApi.changeFile(room.id, id, { name: name.trim() }))) setRenaming(null);
  };
  const upload = async () => {
    const file = await pickFile(HANDOUT_TYPES);
    if (!file) return;
    await run(async () => {
      await filesApi.uploadFile(room.id, file);
      return filesApi.listFiles(room.id);
    });
  };

  if (!isOnline && !listed) return <Banner>{t('classes.needsConnection')}</Banner>;
  return (
    <>
      {teacher ? (
        <View style={styles.bar}>
          {canPickFiles ? (
            <Button size="sm" label={t('files.upload')} loading={busy} disabled={!isOnline} onPress={() => void upload()} />
          ) : (
            <Text style={[styles.meta, { color: palette.textMuted }]}>{t('files.uploadOnWeb')}</Text>
          )}
          {listed?.quota ? (
            <Text style={[styles.meta, { color: palette.textMuted }]}>
              {t('files.room', { used: sizeOf(listed.used ?? 0), quota: sizeOf(listed.quota), each: sizeOf(listed.max_size ?? 0) })}
            </Text>
          ) : null}
        </View>
      ) : null}
      {error ? <Banner tone="error">{error}</Banner> : null}
      {listed === null ? error ? null : <ActivityIndicator color={palette.primary} /> : null}
      {listed?.files.length === 0 ? <Banner>{t(teacher ? 'files.noneTeacher' : 'files.none')}</Banner> : null}
      <View>
        {listed?.files.map((file) => renaming?.id === file.id ? (
          <View key={file.id} style={[styles.line, { borderColor: palette.border }]}>
            <View style={styles.text}>
              <TextField
                label={t('files.name')}
                value={renaming.name}
                onChangeText={(name) => setRenaming({ id: file.id, name })}
                onSubmitEditing={() => void rename(renaming)}
                maxLength={200}
                autoFocus
                editable={!busy}
              />
            </View>
            <Button
              size="sm"
              label={t('common.save')}
              loading={busy}
              disabled={!isOnline || !renaming.name.trim()}
              onPress={() => void rename(renaming)}
            />
            <Button size="sm" variant="ghost" label={t('common.cancel')} disabled={busy} onPress={() => setRenaming(null)} />
          </View>
        ) : (
          <View key={file.id} style={[styles.line, { borderColor: palette.border }]}>
            <StepIcon name="file" color={palette.textMuted} />
            <View style={styles.text}>
              <Text style={[styles.name, { color: palette.text }]}>{file.name}</Text>
              <Text style={[styles.meta, { color: palette.textMuted }]}>
                {[
                  sizeOf(file.size),
                  ...file.units,
                  teacher && file.units.length === 0 && !file.always_available ? t('files.unused') : null,
                ].filter(Boolean).join(' · ')}
              </Text>
            </View>
            {teacher ? (
              <>
                <Button
                  size="sm"
                  variant="ghost"
                  label={t(file.always_available ? 'files.always' : 'files.byPlan')}
                  accessibilityLabel={`${t(file.always_available ? 'files.always' : 'files.byPlan')}: ${file.name}`}
                  disabled={busy || !isOnline}
                  onPress={() =>
                    void run(() => filesApi.changeFile(room.id, file.id, { always_available: !file.always_available }))
                  }
                />
                <Button
                  size="sm"
                  variant="ghost"
                  label={t('files.rename')}
                  accessibilityLabel={`${t('files.rename')}: ${file.name}`}
                  disabled={busy || !isOnline}
                  onPress={() => setRenaming({ id: file.id, name: file.name })}
                />
                <Button
                  size="sm"
                  variant="ghost"
                  label={t('common.delete')}
                  accessibilityLabel={`${t('common.delete')}: ${file.name}`}
                  disabled={busy || !isOnline}
                  onPress={() => setDeleting(file)}
                />
              </>
            ) : null}
            <Button
              size="sm"
              variant="secondary"
              label={t('steps.open')}
              accessibilityLabel={`${t('steps.open')}: ${file.name}`}
              disabled={!isOnline}
              onPress={() => void filesApi.openFile(file.id).catch(failed)}
            />
          </View>
        ))}
      </View>
      <ConfirmDialog
        visible={deleting !== null}
        title={t('files.deleteTitle')}
        message={t(deleting?.units.length ? 'files.deleteUsed' : 'curriculum.deleteConfirm', {
          title: deleting?.name ?? '', units: deleting?.units.join(', ') ?? '',
        })}
        confirmLabel={t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          const { id } = deleting!;
          setDeleting(null);
          void run(() => filesApi.deleteFile(room.id, id));
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  line: {
    flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm,
    borderBottomWidth: 1, paddingVertical: spacing.sm,
  },
  text: wrappingText(180),
  name: { fontSize: 15, fontWeight: '600' },
  meta: { fontSize: 13, lineHeight: 18 },
});
