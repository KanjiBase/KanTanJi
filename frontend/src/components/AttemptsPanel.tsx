import React, { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { useI18n } from '../i18n';
import { shortWhen } from '../lib/when';
import { spacing, useTheme } from '../theme';
import type { AttemptRecord } from '../types';
import { Badge } from './TaskCard';

export type StudentRow = {
  student_id: string;
  display_name: string;
  /** The standing in one line: "3 / 3 · 2 attempts". */
  summary: string;
  /** Colours the summary: passed homework is green. */
  good?: boolean;
};

type Props = {
  rows: StudentRow[];
  /** Fetches one student's attempts, newest first. */
  loadAttempts: (studentId: string) => Promise<AttemptRecord[]>;
  /** What an attempt was at, where there are several things to attempt. */
  partName?: (partId: string | null | undefined) => string | undefined;
};

type Loaded = AttemptRecord[] | 'loading' | { error: string };

/**
 * Who has handed something in, folded away until asked for.
 *
 * Open, there is one line per student with their best result. Clicking a
 * student opens every attempt they made, newest first — fetched then, because
 * a class's full history is rarely wanted and can be long.
 */
export default function AttemptsPanel({ rows, loadAttempts, partName }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const [open, setOpen] = useState(false);
  const [student, setStudent] = useState<string | null>(null);
  const [attempts, setAttempts] = useState<Record<string, Loaded>>({});

  const pick = async (studentId: string) => {
    if (student === studentId) {
      setStudent(null);
      return;
    }
    setStudent(studentId);
    // Always refetched: a retake since the last look should show.
    setAttempts((current) => ({ ...current, [studentId]: 'loading' }));
    try {
      const list = await loadAttempts(studentId);
      setAttempts((current) => ({ ...current, [studentId]: list }));
    } catch (err) {
      setAttempts((current) => ({
        ...current,
        [studentId]: { error: err instanceof ApiError ? err.message : t('common.unknownError') },
      }));
    }
  };

  return (
    <View style={[styles.panel, { borderTopColor: palette.border }]}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        onPress={() => setOpen((value) => !value)}
        style={styles.toggle}
      >
        <Text style={[styles.toggleText, { color: palette.primary }]}>
          {open ? '▾' : '▸'} {t('homework.resultsToggle', { count: rows.length })}
        </Text>
      </Pressable>

      {open
        ? rows.map((row) => {
            const expanded = student === row.student_id;
            const loaded = attempts[row.student_id];
            return (
              <View key={row.student_id}>
                <Pressable
                  accessibilityRole="button"
                  accessibilityState={{ expanded }}
                  accessibilityHint={t('homework.showAttempts')}
                  onPress={() => pick(row.student_id)}
                  style={({ hovered }: any) => [
                    styles.studentRow,
                    { backgroundColor: hovered || expanded ? palette.surfaceAlt : 'transparent' },
                  ]}
                >
                  <Text style={[styles.name, { color: palette.text }]} numberOfLines={1}>
                    {expanded ? '▾' : '▸'} {row.display_name}
                  </Text>
                  <Text style={[styles.summary, { color: row.good ? palette.success : palette.textMuted }]}>
                    {row.summary}
                  </Text>
                </Pressable>

                {expanded ? (
                  <View style={[styles.history, { borderLeftColor: palette.border }]}>
                    {loaded === 'loading' || loaded === undefined ? (
                      <ActivityIndicator size="small" color={palette.primary} />
                    ) : Array.isArray(loaded) ? (
                      loaded.length === 0 ? (
                        <Text style={[styles.summary, { color: palette.textMuted }]}>
                          {t('homework.noAttempts')}
                        </Text>
                      ) : (
                        loaded.map((attempt, index) => (
                          <View key={`${attempt.submitted_at}-${index}`} style={styles.attempt}>
                            <Text style={[styles.when, { color: palette.textMuted }]}>
                              {shortWhen(attempt.submitted_at, language)}
                            </Text>
                            {partName ? (
                              <Text style={[styles.when, { color: palette.textMuted }]}>
                                {partName(attempt.step_id) ?? t('homework.removedPart')}
                              </Text>
                            ) : null}
                            <Text style={[styles.score, { color: palette.text }]}>
                              {attempt.score} / {attempt.max_score}
                              {attempt.max_score > 0
                                ? ` (${Math.round((attempt.score / attempt.max_score) * 100)}%)`
                                : ''}
                            </Text>
                            {attempt.passed === true ? (
                              <Badge tone="success" label={t('homework.passedBadge')} />
                            ) : attempt.passed === false ? (
                              <Badge tone="danger" label={t('homework.notPassedBadge')} />
                            ) : null}
                            {attempt.late ? <Badge tone="warning" label={t('homework.lateBadge')} /> : null}
                            {/* Its time came from the student's device. */}
                            {attempt.offline ? (
                              <Badge tone="muted" label={t('homework.doneOffline')} />
                            ) : null}
                          </View>
                        ))
                      )
                    ) : (
                      <Text style={[styles.summary, { color: palette.danger }]}>{loaded.error}</Text>
                    )}
                  </View>
                ) : null}
              </View>
            );
          })
        : null}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { borderTopWidth: 1, paddingTop: spacing.sm, gap: 2 },
  toggle: { alignSelf: 'flex-start', paddingVertical: spacing.xs },
  toggleText: { fontSize: 14, fontWeight: '700' },
  studentRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    borderRadius: 6,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.sm,
  },
  name: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
  summary: { fontSize: 13 },
  history: {
    marginLeft: spacing.lg,
    marginVertical: spacing.xs,
    paddingLeft: spacing.md,
    borderLeftWidth: 2,
    gap: spacing.xs,
  },
  attempt: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: spacing.sm },
  when: { fontSize: 13, minWidth: 110 },
  score: { fontSize: 13, fontWeight: '600' },
});
