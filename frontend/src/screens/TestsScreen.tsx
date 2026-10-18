import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import ConfirmDialog from '../components/ConfirmDialog';
import Screen from '../components/Screen';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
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
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('tests.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('tests.subtitle')}</Text>
      </View>

      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      <Card>
        <View style={styles.gap}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('tests.new')}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {templates.length > 0
              ? t('tests.newHintTemplates', { count: templates.length })
              : t('tests.newHint')}
          </Text>
          <Button
            label={t('tests.new')}
            onPress={() => navigate('testEditor')}
            fullWidth={!isWide}
          />
        </View>
      </Card>

      {tests === null && error === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : tests?.length === 0 ? (
        <Banner>{t('tests.none')}</Banner>
      ) : (
        <View style={[styles.list, isWide && styles.rowWrap]}>
          {tests?.map((test) => (
            <Card key={test.id} style={isWide ? styles.halfCard : undefined}>
              <View style={styles.cardBody}>
                <View style={styles.headRow}>
                  <Text style={[styles.testTitle, { color: palette.text }]} numberOfLines={2}>
                    {test.title}
                  </Text>
                  {isTemplate(test) ? (
                    <View style={[styles.tag, { backgroundColor: palette.warningSoft }]}>
                      <Text style={[styles.tagText, { color: palette.warning }]}>
                        {t('tests.templateTag')}
                      </Text>
                    </View>
                  ) : null}
                </View>

                {test.description ? (
                  <Text style={[styles.muted, { color: palette.textMuted }]}>
                    {test.description}
                  </Text>
                ) : null}

                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  {t('tests.summary', {
                    count: test.question_count,
                    points: test.total_points,
                  })}
                </Text>

                <Text style={[styles.meta, { color: palette.textMuted }]}>
                  {isTemplate(test)
                    ? t('tests.templateMeta')
                    : t('tests.setFor', { classes: test.classroom_names.join(', ') })}
                </Text>

                {test.available_from ? (
                  <Text style={[styles.meta, { color: palette.primary }]}>
                    {t('tests.opensAt', { when: formatWhen(test.available_from, locale) })}
                  </Text>
                ) : null}

                {/* Who has sat it — the same information homework gives, minus
                    the pass mark and lateness a test does not have. */}
                {isTemplate(test) ? null : (
                  <>
                    <Text style={[styles.meta, { color: palette.textMuted }]}>
                      {t('tests.satProgress', {
                        sat: test.sat_count,
                        total: test.class_size,
                      })}
                    </Text>
                    {test.results.length > 0 ? (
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
                    ) : (
                      <Text style={[styles.meta, { color: palette.textMuted }]}>
                        {t('tests.nobodySatYet')}
                      </Text>
                    )}
                  </>
                )}

                <View style={styles.actions}>
                  <Button
                    label={t('common.edit')}
                    variant="secondary"
                    onPress={() => navigate('testEditor', { testId: test.id })}
                  />
                  {isTemplate(test) ? (
                    <Button
                      label={t('tests.useTemplate')}
                      variant="ghost"
                      onPress={() => navigate('testEditor', { templateId: test.id })}
                    />
                  ) : null}
                  <Button
                    label={t('common.delete')}
                    variant="ghost"
                    onPress={() => {
                      setNotice(null);
                      setDeleting(test);
                    }}
                  />
                </View>
              </View>
            </Card>
          ))}
        </View>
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
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  muted: { fontSize: 15, lineHeight: 22 },
  meta: { fontSize: 13 },
  gap: { gap: spacing.lg },
  list: { gap: spacing.lg },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap' },
  halfCard: { flexGrow: 1, flexBasis: 320 },
  cardBody: { gap: spacing.sm },
  headRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  testTitle: { fontSize: 19, fontWeight: '700', flexShrink: 1 },
  tag: { borderRadius: radius.pill, paddingVertical: 2, paddingHorizontal: spacing.sm },
  tagText: { fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5 },
  results: {
    borderTopWidth: 1,
    paddingTop: spacing.sm,
    marginTop: spacing.xs,
    gap: spacing.xs,
  },
  resultRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  resultName: { fontSize: 14, fontWeight: '600', flexShrink: 1 },
  resultScore: { fontSize: 13 },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
});
