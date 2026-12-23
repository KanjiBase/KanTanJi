import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import ClassLanguage from '../components/ClassLanguage';
import ClassDashboard from '../components/classes/ClassDashboard';
import CopyClassDialog from '../components/classes/CopyClassDialog';
import ClassSettings from '../components/classes/ClassSettings';
import CurriculumTab from '../components/classes/CurriculumTab';
import StudentsTab from '../components/classes/StudentsTab';
import WorkTab from '../components/classes/WorkTab';
import Dialog from '../components/Dialog';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import Report, { DEFAULT_FILTER } from '../components/stats/Report';
import Tabs from '../components/Tabs';
import { Badge } from '../components/TaskCard';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useFocus } from '../context/FocusContext';
import { useNetwork } from '../context/NetworkContext';
import { useI18n, type TranslationKey } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import type { ClassTab } from '../navigation/routes';
import { spacing, useTheme } from '../theme';
import { canTeach, teachesClass, type Classroom } from '../types';

const TAB_LABELS: Record<ClassTab, TranslationKey> = {
  plan: 'classes.tabPlan',
  work: 'classes.tabWork',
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
  const { t, meaningLanguage } = useI18n();
  const { navigate, replace, confirmLeave } = useNavigation();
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
    ...(ownsClass ? (['students', 'progress'] as const) : []),
    'settings',
  ];
  //-- A class without a plan is all homework to its students.
  const first = ownsClass || focused?.unit_count ? 'plan' : 'work';
  const active = picked && tabs.includes(picked) ? picked : first;

  const [dialog, setDialog] = useState<'create' | 'join' | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  //-- The new class's language: the teacher's own until another is picked.
  const [pickedLanguage, setPickedLanguage] = useState<string | null>(null);
  const language = pickedLanguage ?? meaningLanguage;
  const [joinCode, setJoinCode] = useState('');
  const [busy, setBusy] = useState(false);
  //-- A failed create or join is reported in its dialog, which stays open.
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copying, setCopying] = useState<Classroom | null>(null);

  /** Create or join a class, and turn to it. */
  const enter = async (action: () => Promise<Classroom>, message: (room: Classroom) => string) => {
    setDialogError(null);
    setBusy(true);
    try {
      const room = await action();
      setName('');
      setDescription('');
      setPickedLanguage(null);
      setJoinCode('');
      setDialog(null);
      setNotice(message(room));
      await refresh();
      setFocus(room.id);
      if (all) replace('classes');
    } catch (err) {
      setDialogError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const create = () =>
    enter(
      () => teaching.createClassroom(name.trim(), description.trim(), language),
      (room) => t('classes.created', { name: room.name }),
    );
  const join = () =>
    enter(
      () => teaching.joinClassroom(joinCode.trim()),
      (room) => t('classes.joined', { name: room.name }),
    );

  const copied = async (room: Classroom) => {
    setCopying(null);
    setNotice(t('classes.created', { name: room.name }));
    await refresh();
    setFocus(room.id);
    setPicked('plan');
    if (all) replace('classes');
  };

  const openDialog = (which: 'create' | 'join') => {
    setNotice(null);
    setDialogError(null);
    setDialog(which);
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
            {ownsClass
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
                  onPress={() => confirmLeave(() => openDialog('create'))}
                />
              ) : null}
              <Button
                variant={teaches || classrooms?.length ? 'secondary' : 'primary'}
                label={t('classes.join')}
                disabled={!isOnline}
                onPress={() => confirmLeave(() => openDialog('join'))}
              />
            </>
          }
        />
      )}

      {notice ? <Banner tone="success">{notice}</Banner> : null}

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
          onCopied={(room) => void copied(room)}
        />
      ) : null}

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
