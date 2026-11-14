import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { listDecks } from '../api/decks';
import * as teaching from '../api/teaching';
import AssignmentCard from '../components/AssignmentCard';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import Screen from '../components/Screen';
import { TaskGrid, gridItem } from '../components/TaskCard';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import { canTeach, type Assignment, type ClassroomDetail, type DeckMeta } from '../types';

type Props = { classroomId?: string };

export default function ClassroomScreen({ classroomId }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate, goBack } = useNavigation();
  const { user } = useAuth();

  const [classroom, setClassroom] = useState<ClassroomDetail | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const isTeacher = canTeach(user) && classroom?.teacher_id === user?.id;

  const load = useCallback(
    async (signal?: AbortSignal) => {
      if (!classroomId) return;
      setLoading(true);
      try {
        const detail = await teaching.fetchClassroom(classroomId, signal);
        const [homework, deckList] = await Promise.all([
          teaching.listAssignments(classroomId, signal),
          listDecks(signal),
        ]);
        if (signal?.aborted) return;
        setClassroom(detail);
        setAssignments(homework);
        setDecks(deckList);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [classroomId, t],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  //-- Decks the teacher can share: their own, not library courses. One may be
  //-- shared with any number of their classes.
  const myDecks = useMemo(() => decks.filter((deck) => deck.is_owner && deck.is_custom), [decks]);
  const sharedIds = useMemo(() => new Set(classroom?.deck_ids ?? []), [classroom]);

  /**
   * A destructive action waiting on a yes/no.
   *
   * One piece of state and one dialog for all five deletes on this page, rather
   * than five dialogs that drift apart — the only thing that differs between
   * them is the wording and the call.
   */
  const [pending, setPending] = useState<{
    title: string;
    message: string;
    action: () => Promise<unknown>;
    /** The confirm button's label when it is not "Delete": nothing is deleted
     * when a deck stops being shared with this class. */
    confirmLabel?: string;
  } | null>(null);

  const run = async (action: () => Promise<unknown>, message?: string) => {
    setError(null);
    setNotice(null);
    try {
      await action();
      if (message) setNotice(message);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    }
  };

  if (loading && !classroom) {
    return (
      <Screen centerContent>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={palette.primary} />
        </View>
      </Screen>
    );
  }

  if (!classroom) {
    return (
      <Screen centerContent>
        <Card>
          <View style={styles.form}>
            <Banner tone="error">{error ?? t('common.unknownError')}</Banner>
            <Button label={t('common.back')} variant="secondary" onPress={goBack} />
          </View>
        </Card>
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.titleRow}>
        <View style={styles.titleBlock}>
          <Text style={[styles.pageTitle, { color: palette.text }]}>{classroom.name}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {isTeacher
              ? t('classes.members', { count: classroom.member_count })
              : t('classes.taughtBy', { name: classroom.teacher_name })}
          </Text>
        </View>
        {isTeacher ? (
          <Button
            label={t('stats.classButton')}
            variant="secondary"
            onPress={() => navigate('stats', { classroomId: classroom.id })}
          />
        ) : null}
      </View>

      {/* Students are told plainly what their teacher can see. */}
      {!isTeacher ? <Banner>{t('stats.studentNotice')}</Banner> : null}

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {classroom.join_code ? (
        <Card>
          <View style={styles.codeRow}>
            <View style={styles.codeText}>
              <Text style={[styles.codeLabel, { color: palette.textMuted }]}>
                {t('classes.shareCode')}
              </Text>
              <Text style={[styles.code, { color: palette.primary }]} selectable>
                {classroom.join_code}
              </Text>
            </View>
            <Button
              label={t('classes.newCode')}
              variant="ghost"
              onPress={() =>
                run(
                  () => teaching.updateClassroom(classroom.id, { regenerate_code: true }),
                  t('classes.newCodeWarning'),
                )
              }
            />
          </View>
        </Card>
      ) : null}

      {/* -- homework ------------------------------------------------------ */}
      {/* Written on a page of its own (it can be set for several classes);
          this page lists what is set here and gets you there. */}
      <View style={styles.section}>
        <View style={styles.sectionHead}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('homework.title')}</Text>
          {isTeacher ? (
            <Button
              size="sm"
              label={t('homework.new')}
              onPress={() => navigate('homeworkEditor', { classroomId: classroom.id })}
            />
          ) : null}
        </View>
        {assignments.length === 0 ? (
          <Banner>{t('homework.none')}</Banner>
        ) : (
          <TaskGrid wide={isWide}>
            {assignments.map((item) => (
              <AssignmentCard
                key={item.id}
                style={isWide ? gridItem : undefined}
                assignment={item}
                isTeacher={Boolean(isTeacher)}
                onEdit={
                  isTeacher ? () => navigate('homeworkEditor', { assignmentId: item.id }) : undefined
                }
                onDelete={
                  isTeacher
                    ? () =>
                        setPending({
                          title: t('homework.deleteTitle'),
                          message: t('homework.deleteConfirm', { title: item.title }),
                          action: () => teaching.deleteAssignment(item.id),
                        })
                    : undefined
                }
              />
            ))}
          </TaskGrid>
        )}
      </View>

      {/* -- shared decks -------------------------------------------------- */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>
          {t('classes.sharedDecks')}
        </Text>
        {classroom.deck_ids.length === 0 ? (
          <Banner>{t('classes.noSharedDecks')}</Banner>
        ) : (
          <View style={styles.chips}>
            {classroom.deck_ids.map((id) => {
              const deck = decks.find((item) => item.id === id);
              return (
                <View
                  key={id}
                  style={[styles.chip, { backgroundColor: palette.surfaceAlt }]}
                >
                  <Text style={[styles.chipText, { color: palette.text }]}>
                    {deck?.title ?? id}
                  </Text>
                  {isTeacher ? (
                    <Pressable
                      accessibilityRole="button"
                      onPress={() =>
                        setPending({
                          title: t('decks.stopSharing'),
                          message: t('classes.stopSharingConfirm', {
                            title: deck?.title ?? id,
                          }),
                          action: () => teaching.unshareDeck(classroom.id, id),
                          confirmLabel: t('decks.stopSharing'),
                        })
                      }
                    >
                      <Text style={[styles.remove, { color: palette.danger }]}>×</Text>
                    </Pressable>
                  ) : null}
                </View>
              );
            })}
          </View>
        )}

        {isTeacher && myDecks.length > 0 ? (
          <View style={styles.field}>
            <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
              {t('classes.shareDeck')}
            </Text>
            <View style={styles.chips}>
              {myDecks
                .filter((deck) => !sharedIds.has(deck.id))
                .map((deck) => (
                  <Button
                    key={deck.id}
                    label={deck.title}
                    variant="secondary"
                    onPress={() => run(() => teaching.shareDeck(classroom.id, deck.id))}
                  />
                ))}
            </View>
          </View>
        ) : null}
      </View>

      {/* -- students ------------------------------------------------------ */}
      {isTeacher ? (
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('classes.studentList')}
          </Text>
          {classroom.members.length === 0 ? (
            <Banner>{t('classes.noStudents')}</Banner>
          ) : (
            classroom.members.map((member) => (
              <Card key={member.student_id}>
                <View style={styles.memberRow}>
                  <View style={styles.grow}>
                    <Text style={[styles.memberName, { color: palette.text }]}>
                      {member.display_name}
                    </Text>
                    <Text style={[styles.meta, { color: palette.textMuted }]}>
                      @{member.username}
                    </Text>
                  </View>
                  <Button
                    size="sm"
                    variant="secondary"
                    label={t('stats.studentButton')}
                    onPress={() =>
                      navigate('stats', { classroomId: classroom.id, studentId: member.student_id })
                    }
                  />
                  <Button
                    size="sm"
                    label={t('classes.removeStudent')}
                    variant="danger"
                    onPress={() =>
                      setPending({
                        title: t('classes.removeStudent'),
                        message: t('classes.removeStudentConfirm', {
                          name: member.display_name,
                        }),
                        action: () => teaching.removeMember(classroom.id, member.student_id),
                      })
                    }
                  />
                </View>
              </Card>
            ))
          )}
        </View>
      ) : null}

      <View style={styles.footerActions}>
        {isTeacher ? (
          <>
            <Button
              label={classroom.archived ? t('classes.unarchive') : t('classes.archive')}
              variant="secondary"
              onPress={() =>
                run(() =>
                  teaching.updateClassroom(classroom.id, { archived: !classroom.archived }),
                )
              }
            />
            <Button
              label={t('common.delete')}
              variant="danger"
              onPress={() =>
                setPending({
                  title: t('classes.deleteTitle'),
                  message: t('classes.deleteConfirm'),
                  action: async () => {
                    await teaching.deleteClassroom(classroom.id);
                    navigate('classes');
                  },
                })
              }
            />
          </>
        ) : (
          <Button
            label={t('classes.leave')}
            variant="danger"
            onPress={() =>
              setPending({
                title: t('classes.leave'),
                message: t('classes.leaveConfirm'),
                action: async () => {
                  await teaching.leaveClassroom(classroom.id);
                  navigate('classes');
                },
              })
            }
          />
        )}
      </View>

      <ConfirmDialog
        visible={pending !== null}
        title={pending?.title ?? ''}
        message={pending?.message}
        confirmLabel={pending?.confirmLabel ?? t('common.delete')}
        destructive
        onCancel={() => setPending(null)}
        onConfirm={() => {
          const confirmed = pending;
          setPending(null);
          if (confirmed) void run(confirmed.action);
        }}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  centered: { alignItems: 'center', gap: spacing.lg },
  titleRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  titleBlock: { gap: spacing.xs, flexShrink: 1 },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  meta: { fontSize: 13 },
  section: { gap: spacing.md },
  sectionHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  grow: { flexGrow: 1, flexShrink: 1, flexBasis: 0 },
  codeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: spacing.md,
  },
  codeText: { gap: 2 },
  codeLabel: { fontSize: 12 },
  code: { fontSize: 26, fontWeight: '800', letterSpacing: 4 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  chipText: { fontSize: 14, fontWeight: '600' },
  remove: { fontSize: 18, fontWeight: '800' },
  memberRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, flexWrap: 'wrap' },
  memberName: { fontSize: 16, fontWeight: '600' },
  footerActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
