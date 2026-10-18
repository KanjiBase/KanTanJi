import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';

import { useI18n } from '../i18n';
import { isFullyConverted, romajiToKana } from '../lib/romaji';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';

type Props = {
  onSubmit: (reading: string) => void;
  disabled?: boolean;
  submitting?: boolean;
  /**
   * Draft mode, used while sitting a test: the typed reading is reported on
   * every keystroke and the field keeps its contents, so coming back to a
   * question shows what was written. Practice leaves this unset and the field
   * clears itself on submit, because there is no coming back.
   */
  value?: string;
  onChange?: (reading: string) => void;
  submitLabel?: string;
  hideSubmit?: boolean;
};

/**
 * Types the reading in hiragana. Romaji is transliterated as you type, so this
 * works without a Japanese IME installed; typing kana directly also works.
 */
export default function ReadingInput({
  onSubmit,
  disabled = false,
  submitting = false,
  value,
  onChange,
  submitLabel,
  hideSubmit = false,
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [raw, setRaw] = useState(value ?? '');
  const [focused, setFocused] = useState(false);

  // Controlled from outside while a test is being sat: moving between
  // questions has to put the right text back in the box.
  useEffect(() => {
    if (value !== undefined) setRaw(value);
  }, [value]);

  const kana = romajiToKana(raw);
  const finalKana = romajiToKana(raw, { final: true });
  const canSubmit = finalKana.trim().length > 0 && !disabled && !submitting;

  const submit = () => {
    if (!canSubmit) return;
    onSubmit(finalKana);
    // A draft keeps what was typed; a graded answer does not come back.
    if (value === undefined) setRaw('');
  };

  return (
    <View style={styles.wrapper}>
      <TextInput
        value={kana}
        onChangeText={(next) => {
          // The field shows kana, so anything the user appends is romaji to
          // convert on the next keystroke.
          setRaw(next);
          onChange?.(romajiToKana(next, { final: true }));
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

      {hideSubmit ? null : (
        <Button
          label={submitLabel ?? t('quiz.checkAnswer')}
          onPress={submit}
          disabled={!canSubmit}
          loading={submitting}
          fullWidth
        />
      )}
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
