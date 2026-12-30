import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { getExercise } from '../../exercises/registry';
import { useI18n, type TranslationKey } from '../../i18n';
import { spacing, useTheme } from '../../theme';
import type { StatsReport } from '../../types';
import Card from '../Card';
import { percent } from './format';
import KanjiChips from './KanjiChips';
import Meter, { toneFor } from './Meter';
import SeriesCharts from './SeriesCharts';
import StatTiles, { type Tile } from './StatTiles';

/** What was answered: an exercise (its key, for one newer than this app) or a test. */
function modeName(mode: string, t: (key: TranslationKey) => string): string {
  if (mode === 'test') return t('stats.modeTest');
  const exercise = getExercise(mode);
  return exercise ? t(exercise.labelKey) : mode;
}

/** How much was done and how it went: the headline numbers, over time, and per exercise. */
export default function ActivityTab({ report, isClass }: { report: StatsReport; isClass: boolean }) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { totals, thresholds, cards, games } = report;
  const title = [styles.title, { color: palette.text }];

  const tiles: Tile[] = [
    { label: t('stats.answers'), value: String(totals.answers), hint: t('stats.sessionsCount', { count: totals.sessions }) },
    { label: t('stats.accuracy'), value: percent(totals.accuracy, language), hint: t('stats.accuracyHint') },
    isClass
      ? {
          label: t('stats.activeStudents'),
          value: `${(report.students ?? []).filter((s) => s.answers > 0).length} / ${report.subject.member_count ?? 0}`,
        }
      : {
          label: t('stats.streak'),
          value: String(totals.streak ?? 0),
          hint: t('stats.activeDaysCount', { count: totals.active_days }),
        },
    { label: t('stats.kanjiPractised'), value: String(totals.kanji), hint: t('stats.wordsCount', { count: totals.words }) },
  ];
  const strong = report.kanji
    .filter((item) => item.status === 'strong')
    .sort((a, b) => b.answers - a.answers)
    .slice(0, 16);

  return (
    <>
      <StatTiles tiles={tiles} />
      <Card>
        <SeriesCharts series={report.series} bucket={report.bucket} />
      </Card>

      {report.modes.length ? (
        <Card>
          <View style={styles.block}>
            <Text style={title}>{t('stats.byExercise')}</Text>
            {report.modes.map((mode) => (
              <View key={mode.mode} style={styles.modeRow}>
                <View style={styles.modeHead}>
                  <Text style={[styles.modeName, { color: palette.text }]}>{modeName(mode.mode, t)}</Text>
                  <Text style={[styles.modeValue, { color: palette.text }]}>
                    {percent(mode.accuracy, language)}{' '}
                    <Text style={{ color: palette.textMuted }}>· {t('stats.answersCount', { count: mode.answers })}</Text>
                  </Text>
                </View>
                <Meter value={mode.accuracy} tone={toneFor(mode.accuracy, thresholds)} />
              </View>
            ))}
          </View>
        </Card>
      ) : null}

      {cards?.seen ? (
        <Card>
          <View style={styles.block} testID="cards-seen">
            <Text style={title}>{t('stats.cardsTitle')}</Text>
            <Text style={[styles.modeName, { color: palette.text }]}>{t('stats.cardsSeen', { count: cards.seen })}</Text>
            {cards.good !== null ? (
              <Text style={{ color: palette.text }}>
                {t('stats.cardsSplit', { good: cards.good, hard: cards.hard ?? 0, again: cards.again ?? 0 })}
              </Text>
            ) : null}
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t(cards.good !== null ? 'stats.cardsHintMine' : 'stats.cardsHint')}
            </Text>
          </View>
        </Card>
      ) : null}

      {games?.length ? (
        <Card>
          <View style={styles.block} testID="game-answers">
            <Text style={title}>{t('stats.gamesTitle')}</Text>
            {games.map((game) => (
              <Text key={game.app} style={[styles.modeName, { color: palette.text }]}>
                {t('stats.gameAnswers', { app: game.app, count: game.answers })}
              </Text>
            ))}
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('stats.gamesHint')}</Text>
          </View>
        </Card>
      ) : null}

      {!isClass && strong.length ? (
        <Card>
          <View style={styles.block}>
            <Text style={title}>{t('stats.goingWell')}</Text>
            <KanjiChips kanji={strong.map((item) => item.kanji)} tone="success" />
          </View>
        </Card>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  title: { fontSize: 17, fontWeight: '700' },
  hint: { fontSize: 13, lineHeight: 19 },
  modeRow: { gap: 4 },
  modeHead: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md, flexWrap: 'wrap' },
  modeName: { fontSize: 15, fontWeight: '600' },
  modeValue: { fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
