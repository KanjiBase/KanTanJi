import React, { useEffect, useRef, useState } from 'react';
import { Platform, StyleSheet, Text, TextInput, View } from 'react-native';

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
  /**
   * Off for a teacher's question answered in Latin letters ("freshman"): the
   * box then takes text as typed instead of turning it into kana.
   */
  convertRomaji?: boolean;
  /**
   * Puts the cursor in the box as it appears, so the next question can be
   * typed straight away without a tap or click first.
   */
  autoFocus?: boolean;
  /** Replaces the usual "type the reading…" (meaning → word with kanji asked for). */
  placeholder?: string;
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
  convertRomaji = true,
  autoFocus = false,
  placeholder,
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [raw, setRaw] = useState(value ?? '');
  const [focused, setFocused] = useState(false);
  /** What this box last reported through `onChange`. */
  const reported = useRef(value);

  // Controlled from outside while a test is being sat: moving between
  // questions has to put the right text back in the box. Only a value from
  // outside replaces what was typed, though. The box reports the finished kana
  // (a trailing n already ん), and that report comes straight back as `value`:
  // taking it would turn the n of "na" into ん before the a is typed.
  useEffect(() => {
    if (value !== undefined && value !== reported.current) {
      reported.current = value;
      setRaw(value);
    }
  }, [value]);

  const kana = convertRomaji ? romajiToKana(raw) : raw;
  const finalKana = convertRomaji ? romajiToKana(raw, { final: true }) : raw;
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
          if (onChange) {
            reported.current = convertRomaji ? romajiToKana(next, { final: true }) : next;
            onChange(reported.current);
          }
        }}
        onSubmitEditing={submit}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        editable={!disabled && !submitting}
        autoFocus={autoFocus}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="off"
        spellCheck={false}
        returnKeyType="done"
        placeholder={placeholder ?? (convertRomaji ? t('quiz.typePlaceholder') : t('quiz.answerPlaceholder'))}
        placeholderTextColor={palette.textMuted}
        accessibilityLabel={convertRomaji ? 'Reading in hiragana' : 'Answer'}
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
        {!convertRomaji
          ? t('quiz.answerHint')
          : isFullyConverted(kana) || kana.length === 0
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
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  },
  hint: {
    fontSize: 13,
    textAlign: 'center',
  },
});
