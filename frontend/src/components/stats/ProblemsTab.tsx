import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../../i18n';
import { problemItems, problemKanji, problemWords } from '../../lib/statsFilter';
import { spacing, useTheme } from '../../theme';
import type { KanjiStatus, StatsReport } from '../../types';
import Card from '../Card';
import { percent } from './format';
import KanjiChips from './KanjiChips';
import KanjiDetail from './KanjiDetail';
import KanjiGrid from './KanjiGrid';
import MistakeList from './MistakeList';
import PractiseThese from './PractiseThese';
import WordList from './WordList';

type Props = {
  report: StatsReport;
  /** Only what this kind of mistake was made on. */
  kind: string | null;
  isClass: boolean;
  /** Your own: it can be practised and starred. */
  isMine: boolean;
};

/** What goes wrong: words, kanji and kinds of mistake, and for the learner a way to practise them. */
export default function ProblemsTab({ report, kind, isClass, isMine }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { thresholds } = report;
  const [selected, setSelected] = useState<string | null>(null);
  const [folded, setFolded] = useState<ReadonlySet<KanjiStatus>>(() => new Set(['strong', 'few']));
  const [allWords, setAllWords] = useState(false);
  const title = [styles.title, { color: palette.text }];
  const hint = [styles.hint, { color: palette.textMuted }];

  const words = problemWords(report, kind);
  const kanji = kind ? problemKanji(report, kind) : report.kanji;
  const mistakes = kind ? report.mistakes.filter((one) => one.kind === kind) : report.mistakes;
  const confusions = kind ? report.confusions.filter((one) => one.kind === kind) : report.confusions;

  const toggle = (status: KanjiStatus) =>
    setFolded((current) => {
      const next = new Set(current);
      if (!next.delete(status)) next.add(status);
      return next;
    });
  const open = (char: string) => {
    setSelected(char);
    // Its tile is highlighted in the grid: a folded group would hide it.
    const status = report.kanji.find((one) => one.kanji === char)?.status;
    if (status && folded.has(status)) toggle(status);
  };

  return (
    <>
      {isMine ? <PractiseThese items={problemItems(report, kind)} /> : null}

      {isClass && report.revisit?.length ? (
        <Card>
          <View style={styles.block}>
            <Text style={title}>{t('stats.revisitTitle')}</Text>
            <Text style={hint}>
              {t('stats.revisitHint', {
                share: percent(thresholds.revisit_share, language),
                min: thresholds.min_student_answers,
                weak: percent(thresholds.weak, language),
              })}
            </Text>
            <KanjiChips kanji={report.revisit.slice(0, 24)} tone="danger" onSelect={open} />
          </View>
        </Card>
      ) : null}

      {report.words.length ? (
        <Card>
          <View style={styles.block}>
            <View style={styles.titleRow}>
              <Text style={title}>{allWords ? t('stats.wordsAll') : t('stats.wordsWeakest')}</Text>
              <Pressable accessibilityRole="button" onPress={() => setAllWords(!allWords)}>
                <Text style={[styles.link, { color: palette.primary }]}>
                  {allWords ? t('stats.wordsShowWeakest') : t('stats.wordsShowAll')}
                </Text>
              </Pressable>
            </View>
            {allWords || words.length ? (
              <WordList thresholds={thresholds} words={allWords ? report.words : words} starred={isMine} />
            ) : (
              <Text style={hint}>{t('stats.noProblemWords', { min: thresholds.min_answers })}</Text>
            )}
          </View>
        </Card>
      ) : null}

      <Card>
        <View style={styles.block}>
          <Text style={title}>{t('stats.kanjiTitle')}</Text>
          <Text style={hint}>
            {t('stats.kanjiHint', {
              min: thresholds.min_answers,
              weak: percent(thresholds.weak, language),
              strong: percent(thresholds.strong, language),
            })}
          </Text>
          {selected && report.kanji.some((one) => one.kanji === selected) ? (
            <KanjiDetail report={report} kanji={selected} starred={isMine} onClose={() => setSelected(null)} />
          ) : null}
          {kanji.length ? (
            <KanjiGrid
              kanji={kanji}
              selected={selected}
              onSelect={setSelected}
              forClass={isClass}
              collapsed={kind ? NONE : folded}
              onToggle={toggle}
            />
          ) : (
            <Text style={hint}>{t('stats.nothingYet')}</Text>
          )}
        </View>
      </Card>

      <Card>
        <View style={styles.block}>
          <Text style={title}>{t('stats.mistakesTitle')}</Text>
          <Text style={hint}>{t('stats.mistakesHint', { min: thresholds.min_repeats })}</Text>
          <MistakeList mistakes={mistakes} confusions={confusions} forClass={isClass} minRepeats={thresholds.min_repeats} />
        </View>
      </Card>
    </>
  );
}

const NONE: ReadonlySet<KanjiStatus> = new Set();

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  title: { fontSize: 17, fontWeight: '700' },
  titleRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', gap: spacing.md },
  hint: { fontSize: 13, lineHeight: 19 },
  link: { fontSize: 13, fontWeight: '700' },
});
