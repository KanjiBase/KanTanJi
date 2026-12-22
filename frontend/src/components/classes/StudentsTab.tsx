import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { useNavigation } from '../../navigation/NavigationContext';
import { spacing, useTheme } from '../../theme';
import type { Classroom, ClassroomMember } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Card from '../Card';
import ConfirmDialog from '../ConfirmDialog';

type Props = { room: Classroom; onChanged: () => Promise<void> };

/** For its teacher: the code to join with, and who has. */
export default function StudentsTab({ room, onChanged }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isOnline } = useNetwork();
  const [members, setMembers] = useState<ClassroomMember[] | null>(null);
  const [removing, setRemoving] = useState<ClassroomMember | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const detail = await teaching.fetchClassroom(room.id, signal);
        if (!signal?.aborted) setMembers(detail.members);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [room.id, t],
  );
  useEffect(() => {
    if (!isOnline) return;
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, isOnline]);

  const run = async (action: () => Promise<unknown>, message?: string) => {
    setError(null);
    setNotice(null);
    try {
      await action();
      await Promise.all([load(), onChanged()]);
      if (message) setNotice(message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  };

  return (
    <>
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {room.join_code ? (
        <Card>
          <View style={styles.row}>
            <View style={styles.text}>
              <Text style={[styles.meta, { color: palette.textMuted }]}>{t('classes.shareCode')}</Text>
              <Text style={[styles.code, { color: palette.primary }]} selectable>
                {room.join_code}
              </Text>
            </View>
            <Button
              label={t('classes.newCode')}
              variant="ghost"
              disabled={!isOnline}
              onPress={() =>
                run(
                  () => teaching.updateClassroom(room.id, { regenerate_code: true }),
                  t('classes.newCodeWarning'),
                )
              }
            />
          </View>
        </Card>
      ) : null}

      {members === null ? (
        !isOnline ? (
          <Banner>{t('classes.needsConnection')}</Banner>
        ) : error ? null : (
          <ActivityIndicator color={palette.primary} />
        )
      ) : members.length === 0 ? (
        <Banner>{t('classes.noStudents')}</Banner>
      ) : (
        members.map((member) => (
          <Card key={member.student_id}>
            <View style={styles.row}>
              <View style={styles.text}>
                <Text style={[styles.name, { color: palette.text }]}>{member.display_name}</Text>
                <Text style={[styles.meta, { color: palette.textMuted }]}>@{member.username}</Text>
              </View>
              <Button
                size="sm"
                variant="secondary"
                label={t('stats.studentButton')}
                onPress={() => navigate('stats', { classroomId: room.id, studentId: member.student_id })}
              />
              <Button
                size="sm"
                variant="danger"
                label={t('classes.removeStudent')}
                disabled={!isOnline}
                onPress={() => setRemoving(member)}
              />
            </View>
          </Card>
        ))
      )}

      <ConfirmDialog
        visible={removing !== null}
        title={t('classes.removeStudent')}
        message={t('classes.removeStudentConfirm', { name: removing?.display_name ?? '' })}
        confirmLabel={t('classes.removeStudent')}
        destructive
        onCancel={() => setRemoving(null)}
        onConfirm={() => {
          const member = removing;
          setRemoving(null);
          if (member) void run(() => teaching.removeMember(room.id, member.student_id));
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: spacing.md },
  text: { flexGrow: 1, flexShrink: 1, flexBasis: 160, gap: 2 },
  name: { fontSize: 16, fontWeight: '600' },
  meta: { fontSize: 13 },
  code: { fontSize: 26, fontWeight: '800', letterSpacing: 4 },
});
