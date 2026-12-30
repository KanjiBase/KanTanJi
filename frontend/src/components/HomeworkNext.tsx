import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useFocus } from '../context/FocusContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { nextHomework } from '../lib/homework';
import { dayWhen } from '../lib/when';
import { useNavigation } from '../navigation/NavigationContext';
import { cachedAssignments } from '../offline/cache';
import { radius, spacing, useTheme } from '../theme';
import type { Assignment } from '../types';
import Button from './Button';

/** The homework to do next, of the class entered or of any; nothing when there is none. */
export default function HomeworkNext() {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const { focused } = useFocus();
  const { version } = useSync();
  const [homework, setHomework] = useState<Assignment | null>(null);

  useEffect(() => {
    let cancelled = false;
    void cachedAssignments().then((all) => {
      if (!cancelled) setHomework(nextHomework(all ?? [], focused?.id ?? null, Date.now()));
    });
    return () => {
      cancelled = true;
    };
  }, [version, focused?.id]);

  if (!homework) return null;
  return (
    <View style={[styles.row, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      <View style={styles.text}>
        <Text style={[styles.title, { color: palette.text }]}>{t('today.homework', { title: homework.title })}</Text>
        {homework.due_at ? (
          <Text style={{ color: palette.textMuted }}>{dayWhen(homework.due_at, language)}</Text>
        ) : null}
      </View>
      <Button size="sm" variant="secondary" label={t('today.homeworkOpen')} onPress={() => navigate('classes', { tab: 'work' })} />
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.lg,
    padding: spacing.lg,
  },
  text: { flexShrink: 1, gap: spacing.xs },
  title: { fontSize: 15, fontWeight: '600' },
});
