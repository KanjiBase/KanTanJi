import React, { useState } from 'react';
import { Platform, StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';

import { radius, spacing, useTheme } from '../theme';

type Props = TextInputProps & {
  /** Left out for a field that explains itself, like a search box. */
  label?: string;
  errorText?: string | null;
};

export default function TextField({ label, errorText, style, ...inputProps }: Props) {
  const { palette } = useTheme();
  const [focused, setFocused] = useState(false);

  const borderColor = errorText ? palette.danger : focused ? palette.primary : palette.border;

  return (
    <View>
      <View style={styles.field}>
        {label ? <Text style={[styles.label, { color: palette.textMuted }]}>{label}</Text> : null}
        <TextInput
          accessibilityLabel={label}
          {...inputProps}
          onFocus={(event) => {
            setFocused(true);
            inputProps.onFocus?.(event);
          }}
          onBlur={(event) => {
            setFocused(false);
            inputProps.onBlur?.(event);
          }}
          placeholderTextColor={palette.textMuted}
          style={[
            styles.input,
            { backgroundColor: palette.surfaceAlt, borderColor, color: palette.text },
            style,
          ]}
        />
      </View>
      {/* Mounted with no error too: a live region that appears along with its text is not announced. */}
      <Text
        accessibilityLiveRegion="polite"
        style={[styles.error, { color: palette.danger }, errorText ? styles.errorShown : null]}
      >
        {errorText}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  field: {
    gap: spacing.xs,
  },
  label: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  input: {
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    fontSize: 16,
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  },
  error: {
    fontSize: 13,
  },
  errorShown: {
    marginTop: spacing.xs,
  },
});
