import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { lessonNameOf } from '../../lib/languages';
import { radius, spacing, useTheme } from '../../theme';
import type { StatsReport } from '../../types';
import StarButton from '../StarButton';
import { daysAgo, percent } from './format';
import { mistakeName } from './MistakeList';
import Meter, { toneFor } from './Meter';

type Props = { report: StatsReport; kanji: string; /** Your own: it can be made a favourite. */ starred?: boolean; onClose: () => void };

/** One kanji opened from the grid: how it goes, which mistakes, which words. */
export default function KanjiDetail({ report, kanji, starred = false, onClose }: Props) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();
  const stat = report.kanji.find((item) => item.kanji === kanji);
  if (!stat) return null;

  const words = report.words.filter((word) => word.kanji.includes(kanji)).slice(0, 8);
  const confusions = report.confusions.filter(
    (item) => item.word.includes(kanji) || item.confused_with.includes(kanji),
  );
  const mistakes = Object.entries(stat.mistakes);
  const lesson = stat.lesson ? report.lessons.find((item) => item.key === stat.lesson) : null;
  const last = daysAgo(stat.last_at);

  return (
    <View style={[styles.panel, { borderColor: palette.border, backgroundColor: palette.surfaceAlt }]}>
      <View style={styles.head}>
        <Text style={[styles.char, { color: palette.text }]}>{kanji}</Text>
        <View style={styles.summary}>
          <Text style={[styles.big, { color: palette.text }]}>
            {percent(stat.accuracy, language)} · {t('stats.answersCount', { count: stat.answers })}
          </Text>
          <Meter value={stat.accuracy} tone={toneFor(stat.accuracy, report.thresholds)} />
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {[
              t('stats.blamedCount', { count: stat.blamed }),
              last === 0 ? t('stats.lastToday') : t('stats.lastDaysAgo', { count: last }),
              lesson ? lessonNameOf(lesson, meaningLanguage) : null,
              report.students
                ? t('stats.strugglingLong', { count: stat.struggling, total: stat.students })
                : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </Text>
        </View>
        {starred ? <StarButton item={`kanji:${kanji}`} name={kanji} /> : null}
        <Pressable accessibilityRole="button" accessibilityLabel={t('common.close')} onPress={onClose}>
          <Text style={[styles.close, { color: palette.textMuted }]}>×</Text>
        </Pressable>
      </View>

      {mistakes.length ? (
        <View style={styles.block}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('stats.mistakesOnKanji')}</Text>
          <Text style={[styles.text, { color: palette.text }]}>
            {mistakes.map(([kind, count]) => `${mistakeName(kind, t)} ${count}×`).join(' · ')}
          </Text>
        </View>
      ) : null}

      {words.length ? (
        <View style={styles.block}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('stats.wordsWithKanji')}</Text>
          {/* The meaning on a line of its own: beside a long word and its
              reading it had no room left on a phone. */}
          {words.map((word) => (
            <View key={word.key} style={styles.wordRow}>
              <View style={styles.wordHead}>
                <Text style={[styles.word, { color: palette.text }]}>
                  {word.word}
                  {word.reading && word.reading !== word.word ? ` 【${word.reading}】` : ''}
                </Text>
                <Text style={[styles.num, { color: palette.text }]}>
                  {percent(word.accuracy, language)} · {word.answers}×
                </Text>
              </View>
              {word.meaning ? (
                <Text style={[styles.muted, { color: palette.textMuted }]} numberOfLines={2}>
                  {word.meaning}
                </Text>
              ) : null}
            </View>
          ))}
        </View>
      ) : null}

      {confusions.length ? (
        <View style={styles.block}>
          <Text style={[styles.label, { color: palette.textMuted }]}>{t('stats.confusedWith')}</Text>
          <Text style={[styles.text, { color: palette.text }]}>
            {confusions.map((item) => `${item.word} → ${item.confused_with} (${item.count}×)`).join(' · ')}
          </Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.md },
  head: { flexDirection: 'row', gap: spacing.lg, alignItems: 'flex-start' },
  char: { fontSize: 48, fontWeight: '600', lineHeight: 56 },
  summary: { flex: 1, gap: spacing.xs },
  big: { fontSize: 18, fontWeight: '700' },
  close: { fontSize: 24, lineHeight: 24, paddingHorizontal: spacing.xs },
  block: { gap: spacing.xs },
  label: { fontSize: 12, fontWeight: '700' },
  text: { fontSize: 14, lineHeight: 21 },
  muted: { fontSize: 13, lineHeight: 19 },
  grow: { flex: 1 },
  wordRow: { gap: 1 },
  wordHead: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: spacing.md },
  word: { fontSize: 15, fontWeight: '600', flexShrink: 1 },
  num: { fontSize: 13, fontVariant: ['tabular-nums'] },
});
