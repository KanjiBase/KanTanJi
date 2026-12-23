import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { inOrder, parseCharacters } from '../../lib/characters';
import { radius, spacing, useTheme } from '../../theme';
import Button from '../Button';
import TextField from '../TextField';

/** More than these are counted rather than drawn. */
const SHOWN = 80;

type Props = {
  /** The kanji to choose from, as they are taught. */
  order: string[];
  value: string[];
  onChange: (characters: string[]) => void;
  /** Sets worth adding with one press. */
  shortcuts?: { label: string; characters: string[] }[];
};

/** Kanji by their numbers, from one to another, or typed; each chosen one can be taken out again. */
export default function CharacterField({ order, value, onChange, shortcuts = [] }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [typed, setTyped] = useState('');
  const found = parseCharacters(typed, order);
  const put = (characters: string[]) => onChange(inOrder([...new Set([...value, ...characters])], order));
  const add = () => {
    if (found.characters.length === 0) return;
    put(found.characters);
    if (found.unknown.length === 0) setTyped('');
    else setTyped(found.unknown.join(' '));
  };

  return (
    <View style={styles.field}>
      <View style={styles.row}>
        <View style={styles.input}>
          <TextField
            label={t('characters.label')}
            value={typed}
            onChangeText={setTyped}
            placeholder={t('characters.placeholder', { count: order.length })}
            autoCorrect={false}
            onSubmitEditing={add}
            errorText={
              found.unknown.length > 0 && found.characters.length === 0
                ? t('characters.unknown', { what: found.unknown.join(' ') })
                : null
            }
          />
        </View>
        <Button
          size="sm"
          variant="secondary"
          label={found.characters.length > 0 ? t('characters.addCount', { count: found.characters.length }) : t('characters.add')}
          disabled={found.characters.length === 0}
          onPress={add}
        />
      </View>
      <View style={styles.row}>
        {shortcuts
          .filter((one) => one.characters.some((kanji) => !value.includes(kanji)))
          .map((one) => (
            <Button key={one.label} size="sm" variant="ghost" label={`+ ${one.label}`} onPress={() => put(one.characters)} />
          ))}
        {value.length > 0 ? (
          <Button size="sm" variant="ghost" label={t('characters.clear')} onPress={() => onChange([])} />
        ) : null}
      </View>
      {value.length > 0 ? (
        <View style={styles.tiles}>
          {value.slice(0, SHOWN).map((kanji) => (
            <Pressable
              key={kanji}
              accessibilityRole="button"
              accessibilityLabel={t('characters.remove', { kanji })}
              onPress={() => onChange(value.filter((one) => one !== kanji))}
              style={({ hovered }: any) => [
                styles.tile,
                { backgroundColor: palette.primarySoft, borderColor: hovered ? palette.danger : palette.primarySoft },
              ]}
            >
              <Text style={[styles.kanji, { color: palette.text }]}>{kanji}</Text>
            </Pressable>
          ))}
          {value.length > SHOWN ? (
            <Text style={[styles.more, { color: palette.textMuted }]}>{`+${value.length - SHOWN}`}</Text>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: spacing.sm },
  input: { flexGrow: 1, flexBasis: 220, maxWidth: 420 },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  tile: { borderWidth: 1, borderRadius: radius.sm, paddingHorizontal: spacing.sm, paddingVertical: 2 },
  kanji: { fontSize: 20, lineHeight: 28 },
  more: { fontSize: 14, alignSelf: 'center' },
});
