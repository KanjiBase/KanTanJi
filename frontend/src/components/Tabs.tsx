import React from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { spacing, useTheme } from '../theme';

type Props<T extends string> = {
  tabs: { value: T; label: string }[];
  selected: T;
  onSelect: (value: T) => void;
};

/** The parts of one page, on a single line. Scrolls sideways where they do not fit. */
export default function Tabs<T extends string>({ tabs, selected, onSelect }: Props<T>) {
  const { palette } = useTheme();
  return (
    <View style={[styles.line, { borderColor: palette.border }]}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View style={styles.row} accessibilityRole="tablist">
          {tabs.map((tab) => {
            const active = tab.value === selected;
            return (
              <Pressable
                key={tab.value}
                accessibilityRole="tab"
                aria-selected={active}
                onPress={() => onSelect(tab.value)}
                style={({ hovered }: any) => [
                  styles.tab,
                  { borderColor: active ? palette.primary : hovered ? palette.border : 'transparent' },
                ]}
              >
                <Text style={[styles.label, { color: active ? palette.primary : palette.textMuted }]}>{tab.label}</Text>
              </Pressable>
            );
          })}
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  line: { borderBottomWidth: 1 },
  row: { flexDirection: 'row', gap: spacing.lg },
  tab: { paddingVertical: spacing.sm, paddingHorizontal: spacing.xs, borderBottomWidth: 2 },
  label: { fontSize: 15, fontWeight: '600' },
});
