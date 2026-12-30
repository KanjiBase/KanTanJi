import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n, type TranslationKey } from '../../i18n';
import { spanOf } from '../../lib/characters';
import { isDone, partsDone } from '../../lib/curriculum';
import { dayWhen, isPast, shortWhen } from '../../lib/when';
import type { Say } from '../../steps/base';
import { getKind } from '../../steps/registry';
import { radius, spacing, useTheme } from '../../theme';
import type { ClassUnit, Condition, Lesson, Step } from '../../types';
import StepIcon from '../StepIcon';
import { Badge } from '../TaskCard';

type T = (key: TranslationKey, params?: Record<string, string | number>) => string;

/** What the steps of a plan are called in it, by id, for the lines of those that wait for them. */
export function stepNames(units: ClassUnit[], say: Say): Map<string, string> {
  return new Map(
    units.flatMap((unit) =>
      unit.items.flatMap((step): [string, string][] => {
        const kind = getKind(step.kind);
        // A locked one says only its title, which the condition has too.
        if (!kind || step.is_open === false) return [];
        const detail = kind.usesDeck ? kind.detail(step, say) : null;
        return [[step.id, [kind.name(step, say), detail].filter(Boolean).join(' ')]];
      }),
    ),
  );
}

/** What a unit or a step still waits for, in words. */
function waitsText(after: Condition[] | undefined, names: Map<string, string>, t: T): string | null {
  const open = (after ?? []).filter((one) => one.met !== true);
  if (open.length === 0) return null;
  const waited = open.map(({ step_id: step, title, kind }) => names.get(step ?? '') || title || (kind && getKind(kind) ? t(getKind(kind)!.labelKey) : '?'));
  return t('unlock.waits', { what: waited.join(', ') });
}

type MenuProps = {
  label: string;
  open: boolean;
  onPress: () => void;
};

function MenuButton({ label, open, onPress }: MenuProps) {
  const { palette } = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ expanded: open }}
      onPress={onPress}
      style={({ hovered }: any) => [styles.menu, (hovered || open) && { backgroundColor: palette.surfaceAlt }]}
    >
      <Text style={[styles.dots, { color: palette.textMuted }]}>⋯</Text>
    </Pressable>
  );
}

type UnitProps = {
  unit: ClassUnit;
  /** The kanji of the class's ordering, by which its own are told. */
  order?: string[];
  names: Map<string, string>;
  /** How many are in the class, for its teacher. */
  students?: number;
  expanded: boolean;
  onToggle: () => void;
  menu?: Omit<MenuProps, 'label'>;
  /** Under its line, such as the menu's buttons or its editor. */
  under?: React.ReactNode;
  /** Its steps. */
  children?: React.ReactNode;
};

/** One unit: a line saying when it opens and how far it is, its steps under it. */
export function UnitSection({ unit, order, names, students, expanded, onToggle, menu, under, children }: UnitProps) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const parts = partsDone(unit);
  const known = Boolean(unit.before_start);
  const finished = students === undefined && !known && parts !== null && parts.done === parts.total;
  //-- Where a student is, what opens the rest of the plan to them.
  const gate = students === undefined && unit.is_current ? unit.items.find((step) => step.checkpoint && !isDone(step)) : undefined;
  const when =
    unit.opening === 'at' && unit.opens_at
      ? t(unit.is_open || isPast(unit.opens_at) ? (unit.is_open ? 'curriculum.opened' : 'curriculum.opensOnSync') : 'curriculum.opens', {
          when: dayWhen(unit.opens_at, language),
        })
      : unit.opening === 'later'
        ? t('curriculum.noDate')
        : null;
  const waits = waitsText(unit.after, names, t);
  const meta = [
    // Once the date is behind it, only what is waited for keeps it closed.
    unit.is_open || !waits || !isPast(unit.opens_at) ? when : null,
    waits,
    unit.characters?.length ? spanOf(unit.characters, order) : null,
    unit.held_count ? t('unlock.held', { count: unit.held_count }) : null,
    students !== undefined
      ? students > 0 && unit.finished_count != null
        ? t('curriculum.finishedBy', { count: unit.finished_count, total: students })
        : null
      : parts && !finished && !known
        ? t('curriculum.partsDone', parts)
        : null,
    gate ? t('curriculum.passCheckpoint') : null,
  ].filter(Boolean);
  const label = expanded ? t('curriculum.hide') : t('curriculum.show');
  const canOpen = React.Children.count(children) > 0;

  return (
    <View style={[styles.unit, { borderColor: palette.border }]}>
      <View style={styles.line}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`${label}: ${unit.title}`}
          accessibilityState={{ expanded, disabled: !canOpen }}
          disabled={!canOpen}
          onPress={onToggle}
          style={({ hovered }: any) => [styles.unitHead, hovered && { backgroundColor: palette.surfaceAlt }]}
        >
          {unit.is_open ? (
            <Text style={[styles.chevron, { color: palette.textMuted }]}>{expanded ? '▾' : '▸'}</Text>
          ) : (
            <StepIcon name="lock" size={16} color={palette.textMuted} />
          )}
          <View style={styles.unitText}>
            <Text style={[styles.unitTitle, { color: unit.is_open ? palette.text : palette.textMuted }]}>{unit.title}</Text>
            {unit.is_current ? <Badge tone="primary" label={t('curriculum.now')} /> : null}
            {finished ? <Badge tone="success" label={t('curriculum.done')} /> : null}
            {known ? <Badge tone="muted" label={t('curriculum.beforeStart')} /> : null}
            {meta.map((line) => (
              <Text key={line} style={[styles.meta, { color: palette.textMuted }]}>
                {line}
              </Text>
            ))}
          </View>
        </Pressable>
        {menu ? <MenuButton label={t('plan.actionsFor', { title: unit.title })} {...menu} /> : null}
      </View>
      {under ? <View style={styles.steps}>{under}</View> : null}
      {expanded && canOpen ? <View style={styles.steps}>{children}</View> : null}
    </View>
  );
}

type StepProps = {
  step: Step;
  lessons: Record<string, Lesson[]>;
  /** Of the whole plan (`stepNames`). */
  names: Map<string, string>;
  /** Pressing the line; a teacher's opens its editor. */
  onPress?: () => void;
  /** The button at the end of the line. */
  action?: React.ReactNode;
  menu?: Omit<MenuProps, 'label'>;
  /** Under the line. */
  children?: React.ReactNode;
};

/** One step: what it is, how far it is done, and what to do with it. */
export function StepRow({ step, lessons, names, onPress, action, menu, children }: StepProps) {
  const { palette } = useTheme();
  const { t, language: ui, meaningLanguage: language } = useI18n();
  const kind = getKind(step.kind);
  const locked = step.is_open === false;
  const say = { t, language, lessons };
  // A locked one comes without what is in it.
  const name = !kind
    ? step.title || t('steps.unknown')
    : locked && !step.title
      ? t(kind.labelKey)
      : kind.name(step, say);
  const done = isDone(step);
  const meta = [
    kind && !(locked && !step.deck_id) ? kind.detail(step, say) : null,
    step.due_at ? t('curriculum.due', { when: shortWhen(step.due_at, ui) }) : null,
    step.opens_at && !isPast(step.opens_at) ? t('curriculum.opens', { when: dayWhen(step.opens_at, ui) }) : null,
    waitsText(step.after, names, t),
    step.held_count ? t('unlock.held', { count: step.held_count }) : null,
    step.total != null && step.total > 1 && !done
      ? t('curriculum.wordsDone', { done: step.done ?? 0, total: step.total })
      : null,
  ].filter(Boolean);

  const text = (
    <>
      <StepIcon
        name={done ? 'done' : locked && !onPress ? 'lock' : step.kind}
        color={done ? palette.success : palette.textMuted}
      />
      <View style={styles.stepText}>
        <Text style={[styles.name, { color: locked && !onPress ? palette.textMuted : palette.text }]}>{name}</Text>
        {step.checkpoint ? <Badge tone="primary" label={t('curriculum.checkpoint')} /> : null}
        {meta.map((line) => (
          <Text key={line} style={[styles.meta, { color: palette.textMuted }]}>
            {line}
          </Text>
        ))}
      </View>
    </>
  );

  return (
    <View style={styles.step}>
      <View style={styles.line}>
        {onPress ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`${t('common.edit')}: ${name}`}
            onPress={onPress}
            style={({ hovered }: any) => [styles.stepHead, hovered && { backgroundColor: palette.surfaceAlt }]}
          >
            {text}
          </Pressable>
        ) : (
          <View style={styles.stepHead}>{text}</View>
        )}
        {locked && !onPress ? null : action}
        {menu ? <MenuButton label={t('plan.actionsFor', { title: name })} {...menu} /> : null}
      </View>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  unit: { borderBottomWidth: 1, paddingVertical: spacing.xs },
  line: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  unitHead: {
    flex: 1, minWidth: 0, flexDirection: 'row', alignItems: 'center', gap: spacing.sm,
    padding: spacing.sm, borderRadius: radius.sm,
  },
  chevron: { width: 16, fontSize: 15, textAlign: 'center' },
  unitText: { flex: 1, minWidth: 0, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: spacing.md, rowGap: 2 },
  unitTitle: { fontSize: 16, fontWeight: '700' },
  steps: { gap: spacing.xs, paddingLeft: spacing.xl, paddingBottom: spacing.sm },
  step: { gap: spacing.xs },
  stepHead: {
    flex: 1, minWidth: 0, flexDirection: 'row', alignItems: 'center', gap: spacing.sm,
    paddingVertical: spacing.xs + 2, paddingHorizontal: spacing.sm, borderRadius: radius.sm,
  },
  stepText: { flex: 1, minWidth: 0, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', columnGap: spacing.md },
  name: { fontSize: 15, fontWeight: '600' },
  meta: { fontSize: 13, lineHeight: 20 },
  menu: { width: 36, height: 32, alignItems: 'center', justifyContent: 'center', borderRadius: radius.sm },
  dots: { fontSize: 20, lineHeight: 22, fontWeight: '700' },
});
