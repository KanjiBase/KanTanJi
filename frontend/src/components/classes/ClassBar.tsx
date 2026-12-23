import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useFocus } from '../../context/FocusContext';
import { useI18n } from '../../i18n';
import { useNavigation } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';
import Button from '../Button';

/**
 * Which class the learner is in, on the pages that follow it. It only says so:
 * a class is entered on the Classes page, on purpose. Not there for somebody
 * without classes.
 */
export default function ClassBar() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { classrooms, focused, setFocus } = useFocus();
  const { navigate, confirmLeave } = useNavigation();
  if (!classrooms?.length || focused === undefined) return null;

  return (
    <View
      style={[
        styles.bar,
        { backgroundColor: focused ? palette.primarySoft : palette.surfaceAlt, borderColor: palette.border },
      ]}
    >
      <Text style={[styles.text, { color: palette.text }]}>
        {focused ? t('focus.studyingIn', { name: focused.name }) : t('focus.all')}
      </Text>
      <View style={styles.actions}>
        <Button
          size="sm"
          variant="secondary"
          label={focused ? t('focus.change') : t('focus.enterOne')}
          onPress={() => navigate('classes', { all: true })}
        />
        {focused ? (
          <Button
            size="sm"
            variant="ghost"
            label={t('focus.exit')}
            onPress={() => confirmLeave(() => setFocus(null))}
          />
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  text: { fontSize: 15, fontWeight: '700', flexShrink: 1 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
