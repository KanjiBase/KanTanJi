import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import ClassDashboard from '../components/classes/ClassDashboard';
import ClassStart from '../components/classes/ClassStart';
import CreateClass from '../components/classes/CreateClass';
import CopyClassDialog from '../components/classes/CopyClassDialog';
import ClassSettings from '../components/classes/ClassSettings';
import CurriculumTab from '../components/classes/CurriculumTab';
import FilesTab from '../components/classes/FilesTab';
import PublicClasses from '../components/classes/PublicClasses';
import StudentsTab from '../components/classes/StudentsTab';
import WorkTab from '../components/classes/WorkTab';
import Dialog from '../components/Dialog';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import Report from '../components/stats/Report';
import Tabs from '../components/Tabs';
import { Badge } from '../components/TaskCard';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useNetwork } from '../context/NetworkContext';
import { useLearning } from '../hooks/useLearning';
import { useI18n, type TranslationKey } from '../i18n';
import { titleOf } from '../lib/languages';
import { DEFAULT_FILTER } from '../lib/statsFilter';
import { useNavigation } from '../navigation/NavigationContext';
import type { ClassTab } from '../navigation/routes';
import { spacing, useTheme } from '../theme';
import { canTeach, teachesClass, type Classroom } from '../types';

const TAB_LABELS: Record<ClassTab, TranslationKey> = {
  plan: 'classes.tabPlan',
  work: 'classes.tabWork',
  files: 'files.title',
  students: 'classes.tabStudents',
  progress: 'classes.tabProgress',
  settings: 'classes.tabSettings',
};

type Props = { tab?: ClassTab; all?: boolean };

/**
 * Everything to do with your classes. With none entered, all of them to enter
 * one, and the homework and tests of every class under them. Once entered, the
 * page opens on that class every time, on any device, until it is left: its
 * plan, homework and tests, and settings on tabs, with the students and their
 * progress for its teacher. Practise and My progress follow the class too. `all` shows the
 * classes to choose from without leaving the one entered.
 *
 * It opens offline on what the last sync kept; what needs the server says so.
 */
export default function ClassesScreen({ tab, all = false }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate, replace, confirmLeave } = useNavigation();
  const { learning } = useLearning();
  const { user } = useAuth();
  const { isOnline } = useNetwork();
  const { classrooms, focused: entered, setFocus, refresh } = useFocus();
  //-- The class the page is about; null while choosing among all of them.
  const focused = all && entered ? null : entered;
  const teaches = canTeach(user);
  const ownsClass = Boolean(focused && teachesClass(user, focused));
  //-- What is shown is the user's to run, set for them, or with every class
  //-- shown perhaps both: a teacher may have joined a colleague's class.
  const runs = focused ? ownsClass : teaches;
  const attends = focused
    ? !ownsClass
    : !teaches || Boolean(classrooms?.some((room) => !teachesClass(user, room)));

  const [picked, setPicked] = useState<ClassTab | null>(tab ?? null);
  useEffect(() => {
    if (tab) setPicked(tab);
  }, [tab]);
  const tabs: ClassTab[] = [
    'plan',
    'work',
    'files',
    ...(ownsClass ? (['students', 'progress'] as const) : []),
    'settings',
  ];
  //-- A class without a plan is all homework to its students.
  const first = ownsClass || focused?.unit_count ? 'plan' : 'work';
  const active = picked && tabs.includes(picked) ? picked : first;

  const [joining, setJoining] = useState(false);
  const [creating, setCreating] = useState(false);
  const [joinCode, setJoinCode] = useState('');
  const [busy, setBusy] = useState(false);
  //-- A failed join is reported in its dialog, which stays open.
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copying, setCopying] = useState<Classroom | null>(null);
  //-- Just joined a public class: where to start is asked first.
  const [askStart, setAskStart] = useState(false);
  //-- A class that follows another order than the learner's own supplies the new kanji while it is entered.
  const ownOrder = learning?.order?.deck_id ?? null;
  const otherOrder =
    focused && !ownsClass && focused.ordering && ownOrder && focused.ordering.deck_id !== ownOrder
      ? titleOf(focused.ordering, language)
      : null;

  /** Turn to a class just made or joined. */
  const turnTo = async (room: Classroom, message: string) => {
    setNotice(message);
    await refresh();
    setFocus(room.id);
    if (all) replace('classes');
  };
  const join = async () => {
    setDialogError(null);
    setBusy(true);
    try {
      const room = await teaching.joinClassroom(joinCode.trim());
      setJoinCode('');
      setJoining(false);
      await turnTo(room, t('classes.joined', { name: room.name }));
    } catch (err) {
      setDialogError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const made = async (room: Classroom) => {
    setCopying(null);
    setCreating(false);
    setPicked('plan');
    await turnTo(room, t('classes.created', { name: room.name }));
  };

  return (
    <Screen>
      {/* Creating or joining a class is occasional, so it is a button beside
          the title rather than a form at the top of every visit. */}
      {focused ? (
        <View style={styles.header}>
          <Button
            size="sm"
            variant="ghost"
            label="‹"
            accessibilityLabel={t('focus.allClasses')}
            onPress={() => confirmLeave(() => setFocus(null))}
          />
          <Text accessibilityRole="header" style={[styles.title, { color: palette.text }]}>
            {focused.name}
          </Text>
          {focused.archived ? <Badge tone="warning" label={t('classes.archived')} /> : null}
          <Text style={[styles.meta, { color: palette.textMuted }]}>
            {focused.public
              ? t('public.guided')
              : ownsClass
                ? t('classes.members', { count: focused.member_count })
                : t('classes.taughtBy', { name: focused.teacher_name })}
          </Text>
        </View>
      ) : (
        <PageHeader
          title={t('classes.title')}
          subtitle={teaches ? t('classes.teacherSubtitle') : t('classes.studentSubtitle')}
          action={
            <>
              {teaches ? (
                <Button
                  variant={classrooms?.length ? 'secondary' : 'primary'}
                  label={t('classes.create')}
                  disabled={!isOnline}
                  onPress={() =>
                    confirmLeave(() => {
                      setNotice(null);
                      setCreating(true);
                    })
                  }
                />
              ) : null}
              <Button
                variant={teaches || classrooms?.length ? 'secondary' : 'primary'}
                label={t('classes.join')}
                disabled={!isOnline}
                onPress={() =>
                  confirmLeave(() => {
                    setNotice(null);
                    setDialogError(null);
                    setJoining(true);
                  })
                }
              />
            </>
          }
        />
      )}

      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {otherOrder ? <Banner>{t('public.classOrderBanner', { course: otherOrder })}</Banner> : null}
      {focused?.public && !ownsClass ? (
        <ClassStart room={focused} asking={askStart} onChanged={refresh} onClosed={() => setAskStart(false)} />
      ) : null}
      {creating && !focused ? (
        <CreateClass
          own={(classrooms ?? []).filter((room) => teachesClass(user, room))}
          onCreated={made}
          onCopy={setCopying}
          onCancel={() => confirmLeave(() => setCreating(false))}
        />
      ) : null}

      {focused === undefined ? (
        <ActivityIndicator color={palette.primary} />
      ) : (
        <>
          {classrooms === null ? <Banner>{t('classes.needsConnection')}</Banner> : null}
          {classrooms?.length === 0 ? (
            <Banner>{teaches ? t('classes.noneTeacher') : t('classes.none')}</Banner>
          ) : null}
          {focused === null && classrooms?.length ? (
            <ClassDashboard classrooms={classrooms} onCopy={setCopying} />
          ) : null}
          {focused === null ? (
            <PublicClasses
              onEnrolled={(room) => {
                setAskStart(true);
                void turnTo(room, t('classes.joined', { name: room.name }));
              }}
              onEnter={(id) =>
                confirmLeave(() => {
                  setFocus(id);
                  replace('classes');
                })
              }
            />
          ) : null}
          {focused ? (
            <>
              <Tabs<ClassTab>
                selected={active}
                onSelect={(next) => confirmLeave(() => setPicked(next))}
                tabs={tabs.map((value) => ({ value, label: t(TAB_LABELS[value]) }))}
              />
              {active === 'plan' ? (
                <CurriculumTab key={focused.id} room={focused} teacher={ownsClass} onChanged={refresh} />
              ) : active === 'work' ? (
                <WorkTab key={focused.id} classroomId={focused.id} runs={runs} attends={attends} />
              ) : active === 'files' ? (
                <FilesTab key={focused.id} room={focused} teacher={ownsClass} onChanged={refresh} />
              ) : active === 'students' ? (
                <StudentsTab key={focused.id} room={focused} onChanged={refresh} />
              ) : active === 'progress' ? (
                <ClassProgress key={focused.id} classroomId={focused.id} />
              ) : (
                <ClassSettings
                  key={focused.id}
                  room={focused}
                  teacher={ownsClass}
                  onChanged={refresh}
                  onCopy={() => setCopying(focused)}
                />
              )}
            </>
          ) : classrooms?.length || teaches ? (
            // A student without a class has nothing here yet; a teacher may
            // have tests written for no class.
            <WorkTab classroomId={null} runs={runs} attends={attends} />
          ) : null}
        </>
      )}

      {copying ? (
        <CopyClassDialog
          key={copying.id}
          room={copying}
          onClose={() => setCopying(null)}
          onCopied={(room) => void made(room)}
        />
      ) : null}

      <Dialog
        visible={joining}
        title={t('classes.join')}
        subtitle={t('classes.joinHint')}
        onClose={() => setJoining(false)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setJoining(false)}
              style={styles.dialogAction}
            />
            <Button
              label={t('classes.joinAction')}
              onPress={() => void join()}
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
          onSubmitEditing={() => (joinCode.trim() ? void join() : undefined)}
        />
      </Dialog>
    </Screen>
  );
}

function ClassProgress({ classroomId }: { classroomId: string }) {
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const [filter, setFilter] = useState(DEFAULT_FILTER);
  if (!isOnline) return <Banner>{t('classes.needsConnection')}</Banner>;
  return <Report classroomId={classroomId} filter={filter} onFilter={setFilter} />;
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  title: { fontSize: 24, fontWeight: '800', letterSpacing: -0.5, flexShrink: 1 },
  meta: { fontSize: 14, marginLeft: 'auto' },
  dialogAction: { flexGrow: 1, flexBasis: 120 },
});
