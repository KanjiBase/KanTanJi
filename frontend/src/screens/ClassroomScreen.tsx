import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { fetchDeck, listDecks } from '../api/decks';
import * as teaching from '../api/teaching';
import AssignmentCard from '../components/AssignmentCard';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import {
  canTeach,
  type Assignment,
  type AssignmentKind,
  type ClassroomDetail,
  type DeckMeta,
  type Test,
} from '../types';

type Props = { classroomId?: string };

/** Parses `YYYY-MM-DD HH:MM` (or an ISO string) into an ISO timestamp. */
function parseDeadline(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = new Date(trimmed.includes('T') ? trimmed : trimmed.replace(' ', 'T'));
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

export default function ClassroomScreen({ classroomId }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { navigate, goBack } = useNavigation();
  const { user } = useAuth();

  const [classroom, setClassroom] = useState<ClassroomDetail | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [tests, setTests] = useState<Test[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // --- new homework form ---
  const [title, setTitle] = useState('');
  const [instructions, setInstructions] = useState('');
  const [kind, setKind] = useState<AssignmentKind>('deck_practice');
  const [deckId, setDeckId] = useState<string | null>(null);
  const [mode, setMode] = useState('tango_to_imi');
  const [questionCount, setQuestionCount] = useState('10');
  //-- Course decks: the lessons the homework covers (none chosen = all) and
  //-- whether only words the class can already read are asked.
  const [deckLessons, setDeckLessons] = useState<{ key: string; name: string }[]>([]);
  const [lessonKeys, setLessonKeys] = useState<string[]>([]);
  const [readableOnly, setReadableOnly] = useState(false);
  const [testId, setTestId] = useState<string | null>(null);
  const [dueAt, setDueAt] = useState('');
  const [passMark, setPassMark] = useState('60');

  const isTeacher = canTeach(user) && classroom?.teacher_id === user?.id;

  // The chosen deck's lessons, if it is a course.
  useEffect(() => {
    setLessonKeys([]);
    setDeckLessons([]);
    if (!deckId) return;
    let cancelled = false;
    fetchDeck(deckId)
      .then((deck) => {
        if (!cancelled) setDeckLessons((deck.lessons ?? []).map(({ key, name }) => ({ key, name })));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [deckId]);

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
        if (canTeach(user) && detail.teacher_id === user?.id) {
          setTests(await teaching.listTests(signal));
        }
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [classroomId, t, user],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const myDecks = useMemo(() => decks.filter((deck) => deck.is_custom), [decks]);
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
  } | null>(null);

  const run = async (action: () => Promise<unknown>, message?: string) => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await action();
      if (message) setNotice(message);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const createHomework = () =>
    run(async () => {
      if (!classroomId) return;
      const rate = Math.max(0, Math.min(100, Number(passMark) || 0)) / 100;
      const created = await teaching.createAssignment(classroomId, {
        title: title.trim(),
        instructions: instructions.trim(),
        kind,
        deck_id: kind === 'deck_practice' ? deckId : null,
        mode: kind === 'deck_practice' ? mode : null,
        question_count: kind === 'deck_practice' ? Number(questionCount) || 10 : null,
        lesson_keys: kind === 'deck_practice' && lessonKeys.length > 0 ? lessonKeys : null,
        max_level: kind === 'deck_practice' && readableOnly ? 0 : null,
        test_id: kind === 'test' ? testId : null,
        due_at: parseDeadline(dueAt),
        min_pass_rate: rate,
      });
      setTitle('');
      setInstructions('');
      setDueAt('');
      setNotice(t('homework.created', { title: created.title }));
    });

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

  const canSubmit =
    title.trim().length > 0 &&
    (kind === 'deck_practice' ? Boolean(deckId) : Boolean(testId));

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{classroom.name}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {isTeacher
            ? t('classes.members', { count: classroom.member_count })
            : t('classes.taughtBy', { name: classroom.teacher_name })}
        </Text>
      </View>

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
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('homework.title')}</Text>
        {assignments.length === 0 ? (
          <Banner>{t('homework.none')}</Banner>
        ) : (
          assignments.map((item) => (
            <AssignmentCard
              key={item.id}
              assignment={item}
              isTeacher={Boolean(isTeacher)}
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
          ))
        )}
      </View>

      {isTeacher ? (
        <Card>
          <View style={styles.form}>
            <Text style={[styles.sectionTitle, { color: palette.text }]}>
              {t('homework.set')}
            </Text>

            <TextField
              label={t('homework.homeworkTitle')}
              value={title}
              onChangeText={setTitle}
              placeholder={t('homework.homeworkTitlePlaceholder')}
              editable={!busy}
            />
            <TextField
              label={t('homework.instructions', { optional: t('common.optional') })}
              value={instructions}
              onChangeText={setInstructions}
              editable={!busy}
            />

            <View style={styles.field}>
              <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                {t('homework.kind')}
              </Text>
              <OptionRow<AssignmentKind>
                selected={kind}
                onSelect={setKind}
                choices={[
                  { value: 'deck_practice', label: t('homework.kindDeck') },
                  { value: 'test', label: t('homework.kindTest') },
                ]}
              />
            </View>

            {kind === 'deck_practice' ? (
              <>
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                    {t('homework.chooseDeck')}
                  </Text>
                  <OptionRow
                    selected={deckId ?? ''}
                    onSelect={setDeckId}
                    choices={decks.map((deck) => ({ value: deck.id, label: deck.title }))}
                  />
                </View>
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                    {t('homework.chooseMode')}
                  </Text>
                  <OptionRow
                    selected={mode}
                    onSelect={setMode}
                    choices={[
                      { value: 'tango_to_imi', label: t('home.pickMeanings') },
                      { value: 'tango_to_reading', label: t('home.typeReadings') },
                      { value: 'imi_to_tango', label: t('home.pickWords') },
                    ]}
                  />
                </View>
                {deckLessons.length > 0 ? (
                  <View style={styles.field}>
                    <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                      {t('homework.chooseLessons')}
                    </Text>
                    <View style={styles.lessonChips}>
                      {deckLessons.map((lesson) => {
                        const active = lessonKeys.includes(lesson.key);
                        return (
                          <Pressable
                            key={lesson.key}
                            accessibilityRole="checkbox"
                            accessibilityState={{ checked: active }}
                            onPress={() =>
                              setLessonKeys((current) =>
                                active ? current.filter((key) => key !== lesson.key) : [...current, lesson.key],
                              )
                            }
                            style={[
                              styles.lessonChip,
                              {
                                backgroundColor: active ? palette.primarySoft : palette.surface,
                                borderColor: active ? palette.primary : palette.border,
                              },
                            ]}
                          >
                            <Text style={{ color: palette.text, fontWeight: '600' }}>{lesson.name}</Text>
                          </Pressable>
                        );
                      })}
                    </View>
                    <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                      {lessonKeys.length === 0 ? t('homework.allLessons') : t('homework.someLessons', { count: lessonKeys.length })}
                    </Text>
                    <OptionRow<'all' | 'readable'>
                      selected={readableOnly ? 'readable' : 'all'}
                      onSelect={(value) => setReadableOnly(value === 'readable')}
                      choices={[
                        { value: 'all', label: t('practice.wordsAll') },
                        { value: 'readable', label: t('practice.wordsReadable') },
                      ]}
                    />
                  </View>
                ) : null}
                <TextField
                  label={t('homework.questionCount')}
                  value={questionCount}
                  onChangeText={setQuestionCount}
                  keyboardType="number-pad"
                  editable={!busy}
                />
              </>
            ) : (
              <View style={styles.field}>
                <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                  {t('homework.chooseTest')}
                </Text>
                {tests.length === 0 ? (
                  <Banner>{t('tests.none')}</Banner>
                ) : (
                  <OptionRow
                    selected={testId ?? ''}
                    onSelect={setTestId}
                    choices={tests.map((test) => ({
                      value: test.id,
                      label: `${test.title} (${test.question_count})`,
                    }))}
                  />
                )}
                <Button
                  label={t('tests.new')}
                  variant="ghost"
                  onPress={() => navigate('testEditor', { classroomId: classroom.id })}
                />
              </View>
            )}

            <View style={[styles.twoUp, !isWide && styles.stack]}>
              <View style={styles.grow}>
                <TextField
                  label={t('homework.dueDate')}
                  value={dueAt}
                  onChangeText={setDueAt}
                  placeholder={t('homework.dueDatePlaceholder')}
                  editable={!busy}
                />
              </View>
              <View style={styles.grow}>
                <TextField
                  label={t('homework.passMark')}
                  value={passMark}
                  onChangeText={setPassMark}
                  keyboardType="number-pad"
                  editable={!busy}
                />
              </View>
            </View>

            <Button
              label={t('homework.set')}
              onPress={createHomework}
              loading={busy}
              disabled={!canSubmit}
              fullWidth={!isWide}
            />
          </View>
        </Card>
      ) : null}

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
                    label={t('classes.removeStudent')}
                    variant="ghost"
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
              variant="ghost"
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
            variant="ghost"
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
        confirmLabel={t('common.delete')}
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
  lessonChips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  lessonChip: {
    borderWidth: 1.5,
    borderRadius: radius.pill,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
  },
  centered: { alignItems: 'center', gap: spacing.lg },
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  meta: { fontSize: 13 },
  section: { gap: spacing.md },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  twoUp: { flexDirection: 'row', gap: spacing.md },
  stack: { flexDirection: 'column' },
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
  memberRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  memberName: { fontSize: 16, fontWeight: '600' },
  footerActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
