import React, { useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';

import { useI18n } from '../i18n';
import { isFullyConverted, romajiToKana } from '../lib/romaji';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';

type Props = {
  onSubmit: (reading: string) => void;
  disabled?: boolean;
  submitting?: boolean;
};

/**
 * Types the reading in hiragana. Romaji is transliterated as you type, so this
 * works without a Japanese IME installed; typing kana directly also works.
 */
export default function ReadingInput({ onSubmit, disabled = false, submitting = false }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [raw, setRaw] = useState('');
  const [focused, setFocused] = useState(false);

  const kana = romajiToKana(raw);
  const finalKana = romajiToKana(raw, { final: true });
  const canSubmit = finalKana.trim().length > 0 && !disabled && !submitting;

  const submit = () => {
    if (!canSubmit) return;
    onSubmit(finalKana);
    setRaw('');
  };

  return (
    <View style={styles.wrapper}>
      <TextInput
        value={kana}
        onChangeText={(next) => {
          // The field shows kana, so anything the user appends is romaji to
          // convert on the next keystroke.
          setRaw(next);
        }}
        onSubmitEditing={submit}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        editable={!disabled && !submitting}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="off"
        spellCheck={false}
        returnKeyType="done"
        placeholder={t('quiz.typePlaceholder')}
        placeholderTextColor={palette.textMuted}
        accessibilityLabel="Reading in hiragana"
        style={[
          styles.input,
          {
            backgroundColor: palette.surfaceAlt,
            borderColor: focused ? palette.primary : palette.border,
            color: palette.text,
          },
        ]}
      />

      <Text style={[styles.hint, { color: palette.textMuted }]}>
        {isFullyConverted(kana) || kana.length === 0
          ? t('quiz.typeHint')
          : t('quiz.typeIncomplete', { value: kana })}
      </Text>

      <Button label={t('quiz.checkAnswer')} onPress={submit} disabled={!canSubmit} loading={submitting} fullWidth />
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    gap: spacing.md,
  },
  input: {
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingVertical: spacing.lg,
    paddingHorizontal: spacing.lg,
    fontSize: 26,
    textAlign: 'center',
    ...({ outlineStyle: 'none' } as object),
  },
  hint: {
    fontSize: 13,
    textAlign: 'center',
  },
});
