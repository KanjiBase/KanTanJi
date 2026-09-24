import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import AssignmentCard from '../components/AssignmentCard';
import Banner from '../components/Banner';
import Screen from '../components/Screen';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import { canTeach, type Assignment } from '../types';

export default function HomeworkScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { user } = useAuth();
  const teacher = canTeach(user);

  const [assignments, setAssignments] = useState<Assignment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setAssignments(await teaching.listAssignments(undefined, signal));
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [t],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const start = async (assignment: Assignment) => {
    setError(null);
    setStarting(assignment.id);
    try {
      const session = await teaching.startAttempt(assignment.id);
      // The quiz screen picks the session up by id rather than creating one.
      navigate('quiz', { sessionId: session.id, assignmentId: assignment.id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setStarting(null);
    }
  };

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('homework.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {teacher ? t('homework.subtitleTeacher') : t('homework.subtitleStudent')}
        </Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}

      {assignments === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : assignments.length === 0 ? (
        <Banner>{t('homework.none')}</Banner>
      ) : (
        <View style={styles.list}>
          {assignments.map((item) => (
            <View key={item.id} style={styles.item}>
              <Text style={[styles.className, { color: palette.textMuted }]}>
                {item.classroom_name}
              </Text>
              <AssignmentCard
                assignment={item}
                isTeacher={teacher}
                onStart={teacher || starting ? undefined : () => start(item)}
              />
            </View>
          ))}
        </View>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  list: { gap: spacing.lg },
  item: { gap: spacing.xs },
  className: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
});
