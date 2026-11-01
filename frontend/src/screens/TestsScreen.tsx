import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import ConfirmDialog from '../components/ConfirmDialog';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import TaskCard, { Badge, TaskGrid, gridItem } from '../components/TaskCard';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import { isTemplate, type TestForTeacher } from '../types';

/** Reads an ISO timestamp as a short local date and time. */
function formatWhen(iso: string, locale: string): string {
  const when = new Date(iso);
  return when.toLocaleString(locale, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/**
 * The teacher's list of tests.
 *
 * Writing a test is a whole job, so it has its own page (`testEditor`); this
 * screen only lists what exists and gets you there — either empty-handed, from
 * a template, or on an existing test.
 */
export default function TestsScreen() {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { isWide } = useResponsive();
  const { navigate } = useNavigation();

  const [tests, setTests] = useState<TestForTeacher[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<TestForTeacher | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setTests(await teaching.listTests(signal));
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [t],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusy(true);
    setError(null);
    try {
      await teaching.deleteTest(deleting.id);
      setNotice(t('tests.deleted', { title: deleting.title }));
      setDeleting(null);
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const locale = language === 'cs' ? 'cs-CZ' : 'en-GB';
  const templates = (tests ?? []).filter(isTemplate);

  return (
    <Screen>
      <PageHeader
        title={t('tests.title')}
        subtitle={
          templates.length > 0
            ? `${t('tests.subtitle')} ${t('tests.newHintTemplates', { count: templates.length })}`
            : t('tests.subtitle')
        }
        action={<Button label={t('tests.new')} onPress={() => navigate('testEditor')} />}
      />

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      {tests === null && error === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : tests?.length === 0 ? (
        <Banner>{t('tests.none')}</Banner>
      ) : (
        <TaskGrid wide={isWide}>
          {tests?.map((test) => (
            <TaskCard
              key={test.id}
              style={isWide ? gridItem : undefined}
              eyebrow={isTemplate(test) ? null : test.classroom_names.join(', ')}
              title={test.title}
              badges={
                isTemplate(test) ? <Badge tone="warning" label={t('tests.templateTag')} /> : null
              }
              actions={
                <>
                  <Button
                    size="sm"
                    label={t('common.edit')}
                    variant="secondary"
                    onPress={() => navigate('testEditor', { testId: test.id })}
                  />
                  {isTemplate(test) ? (
                    <Button
                      size="sm"
                      label={t('tests.useTemplate')}
                      variant="ghost"
                      onPress={() => navigate('testEditor', { templateId: test.id })}
                    />
                  ) : null}
                  <Button
                    size="sm"
                    label={t('common.delete')}
                    variant="ghost"
                    onPress={() => {
                      setNotice(null);
                      setDeleting(test);
                    }}
                  />
                </>
              }
              footer={
                // Who has sat it — the same information homework gives, minus
                // the pass mark and lateness a test does not have.
                !isTemplate(test) && test.results.length > 0 ? (
                  <View style={[styles.results, { borderTopColor: palette.border }]}>
                    {test.results.map((row) => (
                      <View key={row.student_id} style={styles.resultRow}>
                        <Text style={[styles.resultName, { color: palette.text }]}>
                          {row.display_name}
                        </Text>
                        <Text style={[styles.resultScore, { color: palette.textMuted }]}>
                          {row.best_score} / {row.max_score} ·{' '}
                          {t('homework.attempts', { count: row.attempts })}
                        </Text>
                      </View>
                    ))}
                  </View>
                ) : null
              }
            >
              {test.description ? (
                <Text style={[styles.description, { color: palette.textMuted }]} numberOfLines={3}>
                  {test.description}
                </Text>
              ) : null}

              <TaskCard.Meta>
                {t('tests.summary', { count: test.question_count, points: test.total_points })}
              </TaskCard.Meta>

              {isTemplate(test) ? <TaskCard.Meta>{t('tests.templateMeta')}</TaskCard.Meta> : null}

              {test.available_from ? (
                <TaskCard.Meta tone="primary">
                  {t('tests.opensAt', { when: formatWhen(test.available_from, locale) })}
                </TaskCard.Meta>
              ) : null}

              {isTemplate(test) ? null : (
                <TaskCard.Meta>
                  {t('tests.satProgress', { sat: test.sat_count, total: test.class_size })}
                  {test.results.length > 0 ? '' : ` · ${t('tests.nobodySatYet')}`}
                </TaskCard.Meta>
              )}
            </TaskCard>
          ))}
        </TaskGrid>
      )}

      <ConfirmDialog
        visible={deleting !== null}
        title={t('tests.deleteTitle')}
        message={t('tests.deleteConfirm', { title: deleting?.title ?? '' })}
        confirmLabel={busy ? t('common.loading') : t('common.delete')}
        destructive
        onCancel={() => setDeleting(null)}
        onConfirm={confirmDelete}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  description: { fontSize: 14, lineHeight: 20 },
  results: { borderTopWidth: 1, paddingTop: spacing.sm, gap: spacing.xs },
  resultRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  resultName: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
  resultScore: { fontSize: 13 },
});
