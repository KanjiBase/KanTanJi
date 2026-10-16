import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Dialog from '../components/Dialog';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import { canTeach, type Classroom } from '../types';

export default function ClassesScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();
  const { user } = useAuth();
  const teacher = canTeach(user);

  const [classrooms, setClassrooms] = useState<Classroom[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const created = await teaching.createClassroom(name.trim(), description.trim());
      setName('');
      setDescription('');
      setCreating(false);
      setNotice(t('classes.created', { name: created.name }));
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const join = async () => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const joined = await teaching.joinClassroom(joinCode.trim());
      setJoinCode('');
      setNotice(t('classes.joined', { name: joined.name }));
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('classes.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {teacher ? t('classes.teacherSubtitle') : t('classes.studentSubtitle')}
        </Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      <Card>
        {teacher ? (
          /* Creating a class is occasional, so it lives behind a button rather
             than taking up the top of the page every visit. */
          <View style={styles.form}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>
              {t('classes.yourClasses')}
            </Text>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {t('classes.createHint')}
            </Text>
            <Button
              label={t('classes.create')}
              onPress={() => {
                setError(null);
                setNotice(null);
                setCreating(true);
              }}
              fullWidth={!isWide}
            />
          </View>
        ) : (
          <View style={styles.form}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('classes.join')}</Text>
            <TextField
              label={t('classes.joinCode')}
              value={joinCode}
              onChangeText={setJoinCode}
              placeholder={t('classes.joinCodePlaceholder')}
              autoCapitalize="characters"
              autoCorrect={false}
              editable={!busy}
              onSubmitEditing={join}
            />
            <Button
              label={t('classes.joinAction')}
              onPress={join}
              loading={busy}
              disabled={!joinCode.trim()}
              fullWidth={!isWide}
            />
          </View>
        )}
      </Card>

      {classrooms === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : classrooms.length === 0 ? (
        <Banner>{teacher ? t('classes.noneTeacher') : t('classes.none')}</Banner>
      ) : (
        <View style={[styles.list, isWide && styles.rowWrap]}>
          {classrooms.map((item) => (
            <Card key={item.id} style={isWide ? styles.halfCard : undefined}>
              <View style={styles.cardBody}>
                <View style={styles.headRow}>
                  <Text style={[styles.className, { color: palette.text }]}>{item.name}</Text>
                  {item.archived ? (
                    <View style={[styles.tag, { backgroundColor: palette.warningSoft }]}>
                      <Text style={[styles.tagText, { color: palette.warning }]}>
                        {t('classes.archived')}
                      </Text>
                    </View>
                  ) : null}
                </View>

                {item.description ? (
                  <Text style={[styles.muted, { color: palette.textMuted }]}>
                    {item.description}
                  </Text>
                ) : null}

                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  {teacher
                    ? `${t('classes.members', { count: item.member_count })} · ${t('classes.assignments', { count: item.assignment_count })}`
                    : t('classes.taughtBy', { name: item.teacher_name })}
                </Text>

                {/* The join code is the teacher's to hand out. */}
                {item.join_code ? (
                  <View style={[styles.codeBox, { backgroundColor: palette.surfaceAlt }]}>
                    <Text style={[styles.codeLabel, { color: palette.textMuted }]}>
                      {t('classes.shareCode')}
                    </Text>
                    <Text style={[styles.code, { color: palette.primary }]} selectable>
                      {item.join_code}
                    </Text>
                  </View>
                ) : null}

                <Button
                  label={t('classes.open')}
                  variant="secondary"
                  onPress={() => navigate('classroom', { classroomId: item.id })}
                />
              </View>
            </Card>
          ))}
        </View>
      )}

      <Dialog
        visible={creating}
        title={t('classes.create')}
        subtitle={t('classes.createHint')}
        onClose={() => setCreating(false)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setCreating(false)}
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
      </Dialog>
    </Screen>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  meta: { fontSize: 13 },
  form: { gap: spacing.lg },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  list: { gap: spacing.lg },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap' },
  halfCard: { flexGrow: 1, flexBasis: 320 },
  cardBody: { gap: spacing.md },
  headRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  className: { fontSize: 19, fontWeight: '700', flexShrink: 1 },
  tag: { borderRadius: radius.pill, paddingVertical: 2, paddingHorizontal: spacing.sm },
  tagText: { fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5 },
  codeBox: { borderRadius: radius.md, padding: spacing.md, gap: 2 },
  codeLabel: { fontSize: 12 },
  dialogAction: { flexGrow: 1, flexBasis: 120 },
  code: { fontSize: 24, fontWeight: '800', letterSpacing: 4 },
});
