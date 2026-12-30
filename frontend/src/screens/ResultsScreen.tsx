import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import * as teaching from '../api/teaching';
import Banner from '../components/Banner';
import Button from '../components/Button';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import { releaseNote } from '../components/TestCards';
import TestReview, { formatScore } from '../components/TestReview';
import { useI18n } from '../i18n';
import { shortWhen } from '../lib/when';
import { useNavigation } from '../navigation/NavigationContext';
import { spacing, useTheme } from '../theme';
import type { MyResults } from '../types';

type Props = {
  /** A test sat directly, from the Tests tab. */
  testId?: string;
  /** Homework, and its part that was handed in; it may be left out where there is only one. */
  assignmentId?: string;
  partId?: string;
};

/**
 * Your answers to a test you have handed in: every question with what you
 * answered, the right answer, the teacher's notes on wrong options and the kind
 * of mistake. The newest attempt first; earlier ones are a tap away.
 *
 * The papers come from the server, which keeps each one as it was sat, so the
 * page reads the same however the test is edited afterwards. Until the test's
 * rule lets them out (when it closes, after the last attempt) it sends the
 * scores only, and the page says when the answers will follow.
 */
export default function ResultsScreen({ testId, assignmentId, partId }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { navigate } = useNavigation();
  const [results, setResults] = useState<MyResults | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setResults(null);
    setError(null);
    setChosen(null);
    (async () => {
      try {
        const loaded = assignmentId
          ? await teaching.fetchMyAssignmentResults(assignmentId, partId, controller.signal)
          : testId
            ? await teaching.fetchMyTestResults(testId, controller.signal)
            : null;
        if (controller.signal.aborted) return;
        if (loaded === null) setError(t('results.none'));
        else setResults(loaded);
      } catch (err) {
        if (controller.signal.aborted || (err as Error)?.name === 'AbortError') return;
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    })();
    return () => controller.abort();
  }, [testId, assignmentId, partId, t]);

  const attempts = results?.attempts ?? [];
  const waiting = releaseNote(results?.release, t, language);
  const attempt = attempts.find((item) => item.id === chosen) ?? attempts[0] ?? null;
  const back = (
    <Button
      label={t('nav.homework')}
      variant="secondary"
      onPress={() => navigate('classes', { tab: 'work' })}
    />
  );

  return (
    <Screen>
      <PageHeader
        title={results ? results.title : t('results.title')}
        subtitle={t('results.subtitle')}
        action={back}
      />

      {error ? <Banner tone="error">{error}</Banner> : null}
      {results === null && !error ? <ActivityIndicator color={palette.primary} /> : null}
      {results !== null && attempts.length === 0 ? <Banner>{t('results.none')}</Banner> : null}

      {attempt ? (
        <View style={styles.body}>
          {/* Oldest is attempt 1, so the numbers stay put as more are added. */}
          {attempts.length > 1 ? (
            <OptionRow<string>
              size="sm"
              selected={attempt.id}
              onSelect={setChosen}
              choices={attempts.map((item, index) => ({
                value: item.id,
                label: t('results.attempt', {
                  number: attempts.length - index,
                  score: formatScore(item.score),
                  max: formatScore(item.max_score),
                }),
              }))}
            />
          ) : null}

          <View style={styles.summary}>
            <Text style={[styles.score, { color: palette.text }]}>
              {formatScore(attempt.score)} / {formatScore(attempt.max_score)}
            </Text>
            <Text style={[styles.muted, { color: palette.textMuted }]}>
              {t('results.handedIn', { when: shortWhen(attempt.submitted_at, language) })}
            </Text>
          </View>

          {waiting ? (
            <Banner>{waiting}</Banner>
          ) : attempt.questions.length > 0 ? (
            <TestReview questions={attempt.questions} />
          ) : (
            <Banner>{t('results.notKept')}</Banner>
          )}
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { gap: spacing.lg },
  summary: { gap: spacing.xs },
  score: { fontSize: 34, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
});
