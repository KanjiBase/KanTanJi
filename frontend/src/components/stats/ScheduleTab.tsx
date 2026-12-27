import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { useSync } from '../../context/SyncContext';
import type { Skill } from '../../exercises/base';
import { useDeal } from '../../hooks/useDeal';
import { useScript } from '../../context/ScriptContext';
import { useI18n } from '../../i18n';
import { itemNames, nameShown } from '../../lib/itemNames';
import { itemLevels, levelCounts, type Level } from '../../lib/memory';
import { DEFAULT_SIZE, refsIn, type Deal, type Library } from '../../lib/today';
import { spacing, useTheme } from '../../theme';
import Card from '../Card';
import MemoryBars, { LEVEL_KEYS } from '../MemoryBars';
import OptionRow from '../OptionRow';
import StarButton from '../StarButton';
import { SKILL_KEYS } from './ReportFilters';

const LISTED = 60;
type Shown = Skill | 'all';

/**
 * What is known and how firmly, from the device's own schedule. No dates and
 * nothing about what comes when: PRINCIPLES.md, 9.
 */
export default function ScheduleTab({ deckId }: { deckId: string | null }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { writeWord } = useScript();
  const { version } = useSync();
  const read = useDeal();
  const [deal, setDeal] = useState<(Deal & Library) | null>(null);
  const [skill, setSkill] = useState<Shown>('all');
  const [level, setLevel] = useState<Level | null>(null);

  useEffect(() => {
    if (!read) return;
    let cancelled = false;
    void read(DEFAULT_SIZE).then((next) => {
      if (!cancelled) setDeal(next);
    });
    return () => {
      cancelled = true;
    };
  }, [read, version]);

  const names = useMemo(() => (deal ? itemNames(deal.decks, meaningLanguage) : null), [deal, meaningLanguage]);
  const levels = useMemo(() => {
    if (!deal) return null;
    const deck = deckId ? deal.decks.find((one) => one.id === deckId) : undefined;
    const among = refsIn(deck ? { ...deal, sources: [{ deck, introduces: false }] } : deal);
    return itemLevels(deal.schedule, among, skill === 'all' ? undefined : skill);
  }, [deal, deckId, skill]);
  if (!levels || !names) return <ActivityIndicator color={palette.primary} />;

  const hint = [styles.hint, { color: palette.textMuted }];
  const at = level === null ? [] : [...levels].filter(([, own]) => own === level).map(([item]) => item);

  return (
    <Card>
      <View style={styles.block} testID="schedule">
        <Text style={[styles.title, { color: palette.text }]}>{t('memory.title')}</Text>
        <Text style={hint}>{t('memory.hint')}</Text>
        <OptionRow<Shown>
          size="sm"
          selected={skill}
          onSelect={setSkill}
          choices={[
            { value: 'all', label: t('stats.allSkills') },
            ...(Object.keys(SKILL_KEYS) as Skill[]).map((one) => ({ value: one, label: t(SKILL_KEYS[one]) })),
          ]}
        />
        <MemoryBars counts={levelCounts(levels)} selected={level} onSelect={(next) => setLevel(next === level ? null : next)} />
        {level === null ? (
          <Text style={hint}>{t('memory.tapBar')}</Text>
        ) : (
          <>
            <Text style={[styles.subtitle, { color: palette.text }]}>{t(LEVEL_KEYS[level])}</Text>
            {at.length === 0 ? <Text style={hint}>{t('memory.none')}</Text> : null}
            {at.slice(0, LISTED).map((item) => {
              const name = names.get(item);
              if (!name) return null;
              const text = nameShown(item, name, writeWord);
              return (
                <View key={item} style={[styles.row, { borderColor: palette.border }]}>
                  <View style={styles.text}>
                    <Text style={[styles.word, { color: palette.text }]}>
                      {text}
                      {name.reading && name.reading !== text ? (
                        <Text style={{ color: palette.textMuted, fontSize: 14, fontWeight: '400' }}> 【{name.reading}】</Text>
                      ) : null}
                    </Text>
                    <Text style={hint} numberOfLines={2}>{name.meaning}</Text>
                  </View>
                  <StarButton item={item} name={text} />
                </View>
              );
            })}
            {at.length > LISTED ? <Text style={hint}>{t('memory.more', { count: at.length - LISTED })}</Text> : null}
          </>
        )}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  title: { fontSize: 17, fontWeight: '700' },
  subtitle: { fontSize: 15, fontWeight: '700' },
  hint: { fontSize: 13, lineHeight: 19 },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, borderTopWidth: 1, paddingTop: spacing.md },
  text: { flex: 1, gap: 2 },
  word: { fontSize: 17, fontWeight: '600' },
});
