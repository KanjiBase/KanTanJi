import React from 'react';
import { Pressable, StyleSheet, Text } from 'react-native';

import { useFocus } from '../../context/FocusContext';
import { useI18n } from '../../i18n';
import { useNavigation } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';

/**
 * Which class the learner is in, on the pages that follow it, as one line.
 * Tapping it opens the class, where it is exited or left; a class is entered
 * on the Classes page, on purpose. Not there for somebody without classes.
 */
export default function ClassBar() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { classrooms, focused } = useFocus();
  const { navigate } = useNavigation();
  if (!classrooms?.length || focused === undefined) return null;

  return (
    <Pressable
      accessibilityRole="button"
      testID="class-bar"
      onPress={() => (focused ? navigate('classes') : navigate('classes', { all: true }))}
      style={({ pressed }) => [
        styles.bar,
        { backgroundColor: focused ? palette.primarySoft : palette.surfaceAlt, borderColor: palette.border, opacity: pressed ? 0.7 : 1 },
      ]}
    >
      <Text style={[styles.text, { color: palette.text }]} numberOfLines={1}>
        {focused ? t('focus.studyingIn', { name: focused.name }) : t('focus.all')}
      </Text>
      <Text style={[styles.text, { color: palette.textMuted }]}>›</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
  },
  text: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
});
