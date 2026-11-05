import React from 'react';
import { StyleSheet, Text, View, type ViewStyle } from 'react-native';

import { radius, spacing, useTheme } from '../theme';
import Card from './Card';

export type BadgeTone = 'success' | 'danger' | 'warning' | 'primary' | 'muted';

type Props = {
  /** A small line above the title, such as the class it belongs to. */
  eyebrow?: string | null;
  title: string;
  badges?: React.ReactNode;
  /** Short labels under the title, such as the classes it is set for. */
  tags?: string[];
  /** The details under the title: short lines of `TaskCard.Meta`. */
  children?: React.ReactNode;
  /** Buttons, kept on the right of the text so the card stays short. */
  actions?: React.ReactNode;
  /** Anything that needs the full width, under the rest (a results table). */
  footer?: React.ReactNode;
  style?: ViewStyle;
};

/**
 * One row of a list of things to do or manage: classes, homework, tests.
 *
 * Every such list used to lay its cards out differently, with the button under
 * the text. They now share this shape, so homework and tests look alike and a
 * card is only as tall as its text.
 */
export default function TaskCard({
  eyebrow,
  title,
  badges,
  tags,
  children,
  actions,
  footer,
  style,
}: Props) {
  const { palette } = useTheme();

  return (
    <Card style={[styles.card, style ?? {}]}>
      <View style={styles.row}>
        <View style={styles.text}>
          {eyebrow ? (
            <Text style={[styles.eyebrow, { color: palette.textMuted }]} numberOfLines={1}>
              {eyebrow}
            </Text>
          ) : null}
          <View style={styles.headRow}>
            <Text style={[styles.title, { color: palette.text }]} numberOfLines={2}>
              {title}
            </Text>
            {badges}
          </View>
          {tags && tags.length > 0 ? (
            <View style={styles.tags}>
              {tags.map((tag, index) => (
                <Tag key={`${tag}-${index}`} label={tag} />
              ))}
            </View>
          ) : null}
          {children}
        </View>
        {actions ? <View style={styles.actions}>{actions}</View> : null}
      </View>
      {footer}
    </Card>
  );
}

function Meta({ children, tone }: { children: React.ReactNode; tone?: BadgeTone }) {
  const { palette } = useTheme();
  const colors: Record<BadgeTone, string> = {
    success: palette.success,
    danger: palette.danger,
    warning: palette.warning,
    primary: palette.primary,
    muted: palette.textMuted,
  };
  return <Text style={[styles.meta, { color: colors[tone ?? 'muted'] }]}>{children}</Text>;
}

export function Badge({ tone, label }: { tone: BadgeTone; label: string }) {
  const { palette } = useTheme();
  const colors: Record<BadgeTone, [string, string]> = {
    success: [palette.successSoft, palette.success],
    danger: [palette.dangerSoft, palette.danger],
    warning: [palette.warningSoft, palette.warning],
    primary: [palette.primarySoft, palette.primary],
    muted: [palette.surfaceAlt, palette.textMuted],
  };
  const [background, text] = colors[tone];
  return (
    <View style={[styles.badge, { backgroundColor: background }]}>
      <Text style={[styles.badgeText, { color: text }]}>{label}</Text>
    </View>
  );
}

/** A neutral label, such as a class name. Not a status: that is a `Badge`. */
export function Tag({ label }: { label: string }) {
  const { palette } = useTheme();
  return (
    <View style={[styles.tag, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}>
      <Text style={[styles.tagText, { color: palette.textMuted }]} numberOfLines={1}>
        {label}
      </Text>
    </View>
  );
}

TaskCard.Meta = Meta;

/** A list of cards: two columns when there is room for them. */
export function TaskGrid({ children, wide }: { children: React.ReactNode; wide: boolean }) {
  return <View style={[styles.grid, wide && styles.gridWide]}>{children}</View>;
}

/** The style a card takes inside a wide `TaskGrid`. */
export const gridItem: ViewStyle = { flexGrow: 1, flexBasis: 360, minWidth: 0 };

const styles = StyleSheet.create({
  card: { padding: spacing.lg, gap: spacing.sm },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  text: { flex: 1, minWidth: 0, gap: spacing.xs },
  eyebrow: {
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  headRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  title: { fontSize: 17, fontWeight: '700', flexShrink: 1 },
  meta: { fontSize: 13, lineHeight: 19 },
  actions: { alignItems: 'stretch', gap: spacing.xs },
  badge: { borderRadius: radius.pill, paddingVertical: 2, paddingHorizontal: spacing.sm },
  badgeText: { fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  tag: {
    borderRadius: radius.pill,
    borderWidth: 1,
    paddingVertical: 1,
    paddingHorizontal: spacing.sm,
    maxWidth: '100%',
  },
  tagText: { fontSize: 12, fontWeight: '600' },
  grid: { gap: spacing.md },
  gridWide: { flexDirection: 'row', flexWrap: 'wrap' },
});
