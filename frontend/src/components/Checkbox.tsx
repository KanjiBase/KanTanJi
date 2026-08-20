import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { radius, useTheme } from '../theme';

export type CheckState = 'checked' | 'unchecked' | 'partial';

type Props = {
  state: CheckState;
  size?: number;
};

/** Purely presentational — wrap it in a Pressable to make it interactive. */
export default function Checkbox({ state, size = 22 }: Props) {
  const { palette } = useTheme();
  const active = state !== 'unchecked';

  return (
    <View
      style={[
        styles.box,
        {
          width: size,
          height: size,
          borderRadius: radius.sm,
          backgroundColor: active ? palette.primary : 'transparent',
          borderColor: active ? palette.primary : palette.border,
        },
      ]}
    >
      {state === 'checked' ? (
        <Text style={[styles.mark, { color: palette.primaryText, fontSize: size * 0.6 }]}>✓</Text>
      ) : null}
      {state === 'partial' ? (
        <View style={[styles.dash, { backgroundColor: palette.primaryText, width: size * 0.5 }]} />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  mark: {
    fontWeight: '900',
    lineHeight: undefined,
  },
  dash: {
    height: 2,
    borderRadius: 1,
  },
});
