import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import ClassLanguage from '../components/ClassLanguage';
import Dialog from '../components/Dialog';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import TaskCard, { Badge, TaskGrid, gridItem } from '../components/TaskCard';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import { canTeach, type Classroom } from '../types';

export default function ClassesScreen() {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user } = useAuth();
  const teacher = canTeach(user);

  const [classrooms, setClassrooms] = useState<Classroom[] | null>(null);
  const [dialog, setDialog] = useState<'create' | 'join' | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  //-- The new class's language: the teacher's own until another is picked.
  const [pickedLanguage, setPickedLanguage] = useState<string | null>(null);
  const language = pickedLanguage ?? meaningLanguage;
  const [joinCode, setJoinCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  //-- A failed create or join is reported in its dialog, which stays open.
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      setClassrooms(await teaching.listClassrooms(signal));
    } catch (err) {
      if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  }, [t]);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const create = async () => {
    setDialogError(null);
    setBusy(true);
    try {
      const created = await teaching.createClassroom(name.trim(), description.trim(), language);
      setName('');
      setDescription('');
      setPickedLanguage(null);
      setDialog(null);
      setNotice(t('classes.created', { name: created.name }));
      await refresh();
    } catch (err) {
      setDialogError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const join = async () => {
    setDialogError(null);
    setBusy(true);
    try {
      const joined = await teaching.joinClassroom(joinCode.trim());
      setJoinCode('');
      setDialog(null);
      setNotice(t('classes.joined', { name: joined.name }));
      await refresh();
    } catch (err) {
      setDialogError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const openDialog = (which: 'create' | 'join') => {
    setError(null);
    setNotice(null);
    setDialogError(null);
    setDialog(which);
  };

  return (
    <Screen>
      {/* Creating or joining a class is occasional, so it is a button beside
          the title rather than a form at the top of every visit. */}
      <PageHeader
        title={t('classes.title')}
        subtitle={teacher ? t('classes.teacherSubtitle') : t('classes.studentSubtitle')}
        action={
          teacher ? (
            <Button label={t('classes.create')} onPress={() => openDialog('create')} />
          ) : (
            <Button label={t('classes.join')} onPress={() => openDialog('join')} />
          )
        }
      />

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {classrooms === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : classrooms.length === 0 ? (
        <Banner>{teacher ? t('classes.noneTeacher') : t('classes.none')}</Banner>
      ) : (
        <TaskGrid wide={isWide}>
          {classrooms.map((item) => (
            <TaskCard
              key={item.id}
              style={isWide ? gridItem : undefined}
              title={item.name}
              badges={item.archived ? <Badge tone="warning" label={t('classes.archived')} /> : null}
              actions={
                <Button
                  size="sm"
                  label={t('classes.open')}
                  variant="secondary"
                  onPress={() => navigate('classroom', { classroomId: item.id })}
                />
              }
            >
              {item.description ? (
                <Text style={[styles.description, { color: palette.textMuted }]} numberOfLines={2}>
                  {item.description}
                </Text>
              ) : null}

              <TaskCard.Meta>
                {teacher
                  ? `${t('classes.members', { count: item.member_count })} · ${t('classes.assignments', { count: item.assignment_count })}`
                  : t('classes.taughtBy', { name: item.teacher_name })}
              </TaskCard.Meta>

              {/* The join code is the teacher's to hand out. */}
              {item.join_code ? (
                <View style={styles.codeRow}>
                  <Text style={[styles.codeLabel, { color: palette.textMuted }]}>
                    {t('classes.joinCode')}
                  </Text>
                  <Text
                    style={[styles.code, { color: palette.primary, backgroundColor: palette.surfaceAlt }]}
                    selectable
                  >
                    {item.join_code}
                  </Text>
                </View>
              ) : null}
            </TaskCard>
          ))}
        </TaskGrid>
      )}

      <Dialog
        visible={dialog === 'create'}
        title={t('classes.create')}
        subtitle={t('classes.createHint')}
        onClose={() => setDialog(null)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setDialog(null)}
              style={styles.dialogAction}
            />
            <Button
              label={t('classes.create')}
              onPress={create}
              loading={busy}
              disabled={!name.trim()}
              style={styles.dialogAction}
            />
          </>
        }
      >
        {dialogError ? <Banner tone="error">{dialogError}</Banner> : null}
        <TextField
          label={t('classes.className')}
          value={name}
          onChangeText={setName}
          placeholder={t('classes.classNamePlaceholder')}
          editable={!busy}
        />
        <TextField
          label={t('classes.description', { optional: t('common.optional') })}
          value={description}
          onChangeText={setDescription}
          editable={!busy}
        />
        <ClassLanguage selected={language} onSelect={setPickedLanguage} />
      </Dialog>

      <Dialog
        visible={dialog === 'join'}
        title={t('classes.join')}
        subtitle={t('classes.joinHint')}
        onClose={() => setDialog(null)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setDialog(null)}
              style={styles.dialogAction}
            />
            <Button
              label={t('classes.joinAction')}
              onPress={join}
              loading={busy}
              disabled={!joinCode.trim()}
              style={styles.dialogAction}
            />
          </>
        }
      >
        {dialogError ? <Banner tone="error">{dialogError}</Banner> : null}
        <TextField
          label={t('classes.joinCode')}
          value={joinCode}
          onChangeText={setJoinCode}
          placeholder={t('classes.joinCodePlaceholder')}
          autoCapitalize="characters"
          autoCorrect={false}
          autoFocus
          editable={!busy}
          onSubmitEditing={() => (joinCode.trim() ? join() : undefined)}
        />
      </Dialog>
    </Screen>
  );
}

const styles = StyleSheet.create({
  description: { fontSize: 14, lineHeight: 20 },
  codeRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, marginTop: spacing.xs },
  codeLabel: { fontSize: 13 },
  code: {
    fontSize: 16,
    fontWeight: '800',
    letterSpacing: 3,
    borderRadius: radius.sm,
    paddingVertical: 2,
    paddingHorizontal: spacing.sm,
    overflow: 'hidden',
  },
  dialogAction: { flexGrow: 1, flexBasis: 120 },
});
