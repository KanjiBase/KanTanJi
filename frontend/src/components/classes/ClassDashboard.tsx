import React, { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { useAuth } from '../../context/AuthContext';
import { useFocus } from '../../context/FocusContext';
import { useNetwork } from '../../context/NetworkContext';
import { useResponsive } from '../../hooks/useResponsive';
import { useI18n } from '../../i18n';
import { useNavigation } from '../../navigation/NavigationContext';
import { spacing } from '../../theme';
import { teachesClass, type Classroom } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import TaskCard, { Badge, TaskGrid, gridItem } from '../TaskCard';
import TextField from '../TextField';

/** With more classes than this, they can be searched. */
const SEARCH_FROM = 7;

type Props = { classrooms: Classroom[]; onCopy: (room: Classroom) => void };

/** Every class, to enter one. Archived ones come last. */
export default function ClassDashboard({ classrooms, onCopy }: Props) {
  const { t } = useI18n();
  const { isWide } = useResponsive();
  const { user } = useAuth();
  const { isOnline } = useNetwork();
  const { focused, setFocus } = useFocus();
  const { replace, confirmLeave } = useNavigation();
  const [query, setQuery] = useState('');

  const needle = query.trim().toLocaleLowerCase();
  const shown = classrooms
    .filter((room) => !needle || room.name.toLocaleLowerCase().includes(needle))
    .sort((a, b) => Number(a.archived) - Number(b.archived));

  const enter = (room: Classroom) =>
    confirmLeave(() => {
      setFocus(room.id);
      replace('classes');
    });

  return (
    <>
      {classrooms.length >= SEARCH_FROM ? (
        <View style={styles.search}>
          <TextField label={t('focus.search')} value={query} onChangeText={setQuery} autoCorrect={false} />
        </View>
      ) : null}
      {shown.length === 0 ? <Banner>{t('focus.noMatches')}</Banner> : null}
      <TaskGrid wide={isWide}>
        {shown.map((room) => {
          const teacher = teachesClass(user, room);
          return (
            <TaskCard
              key={room.id}
              style={isWide ? gridItem : undefined}
              title={room.name}
              badges={
                <>
                  {room.id === focused?.id ? <Badge tone="primary" label={t('classes.entered')} /> : null}
                  {teacher ? <Badge tone="muted" label={t('classes.youTeach')} /> : null}
                  {room.archived ? <Badge tone="warning" label={t('classes.archived')} /> : null}
                </>
              }
              actions={
                <>
                  <Button
                    size="sm"
                    label={t('classes.enter')}
                    accessibilityLabel={t('classes.enterNamed', { name: room.name })}
                    onPress={() => enter(room)}
                  />
                  {teacher ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      label={t('copy.action')}
                      accessibilityLabel={t('copy.title', { name: room.name })}
                      disabled={!isOnline}
                      onPress={() => onCopy(room)}
                    />
                  ) : null}
                </>
              }
            >
              {room.description ? <TaskCard.Meta>{room.description}</TaskCard.Meta> : null}
              {room.unit_title ? (
                <TaskCard.Meta tone="primary">{t('classes.now', { title: room.unit_title })}</TaskCard.Meta>
              ) : null}
              <TaskCard.Meta>
                {room.public
                  ? t('public.guided')
                  : teacher
                    ? t('classes.members', { count: room.member_count })
                    : t('classes.taughtBy', { name: room.teacher_name })}
              </TaskCard.Meta>
            </TaskCard>
          );
        })}
      </TaskGrid>
    </>
  );
}

const styles = StyleSheet.create({
  search: { width: '100%', maxWidth: 420 },
});
