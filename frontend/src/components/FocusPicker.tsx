import React from 'react';
import { StyleSheet, View } from 'react-native';

import { useFocus } from '../context/FocusContext';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import SearchSelect from './SearchSelect';

type Props = {
  label?: string;
  /** What no class in particular is called on this page. */
  allLabel?: string;
  /** Also offer archived classes: for managing them, not for studying. */
  archived?: boolean;
};

/**
 * Which class to study for, shared by the pages that follow it. Not there for
 * somebody without classes, who has nothing to choose.
 */
export default function FocusPicker({ label, allLabel, archived = false }: Props) {
  const { t } = useI18n();
  const { classrooms, focused, setFocus } = useFocus();
  const { confirmLeave } = useNavigation();
  if (!classrooms?.length || focused === undefined) return null;

  const all = allLabel ?? t('focus.all');
  return (
    <View style={styles.field}>
      <SearchSelect
        label={label ?? t('focus.label')}
        multiple={false}
        options={[
          { value: '', label: all },
          ...classrooms
            .filter((room) => archived || !room.archived || room.id === focused?.id)
            .map((room) => ({
              value: room.id,
              label: room.name,
              hint: room.archived ? t('classes.archived') : undefined,
            })),
        ]}
        selected={[focused?.id ?? '']}
        // The page turns to that class, so changes not saved for this one are asked about.
        onChange={(values) => confirmLeave(() => setFocus(values[0] || null))}
        placeholder={all}
        searchPlaceholder={t('focus.search')}
        noMatches={t('focus.noMatches')}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  field: { width: '100%', maxWidth: 420 },
});
