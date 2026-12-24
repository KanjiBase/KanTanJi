import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n, type I18nValue, type TranslationKey } from '../../i18n';
import { radius, spacing, useTheme } from '../../theme';
import type { Confusion, MistakeStat } from '../../types';
import { percent } from './format';

const NAMES: Record<string, [TranslationKey, TranslationKey]> = {
  other_reading: ['stats.mistake.other_reading', 'stats.mistake.other_readingHint'],
  dakuten: ['stats.mistake.dakuten', 'stats.mistake.dakutenHint'],
  small_tsu: ['stats.mistake.small_tsu', 'stats.mistake.small_tsuHint'],
  long_vowel: ['stats.mistake.long_vowel', 'stats.mistake.long_vowelHint'],
  small_kana: ['stats.mistake.small_kana', 'stats.mistake.small_kanaHint'],
  wrong_kana: ['stats.mistake.wrong_kana', 'stats.mistake.wrong_kanaHint'],
  blank: ['stats.mistake.blank', 'stats.mistake.blankHint'],
  wrong: ['stats.mistake.wrong', 'stats.mistake.wrongHint'],
  shared_kanji: ['stats.mistake.shared_kanji', 'stats.mistake.shared_kanjiHint'],
  same_reading: ['stats.mistake.same_reading', 'stats.mistake.same_readingHint'],
  other_choice: ['stats.mistake.other_choice', 'stats.mistake.other_choiceHint'],
};

export const MISTAKE_KINDS = Object.keys(NAMES);

/** A mistake kind's short name ("Small っ"). */
export function mistakeName(kind: string, t: I18nValue['t']): string {
  const keys = NAMES[kind];
  return keys ? t(keys[0]) : kind;
}

type Props = {
  mistakes: MistakeStat[];
  confusions: Confusion[];
  /** A class: say how many students made each. */
  forClass?: boolean;
  /** Mix-ups and examples made fewer times are not listed (the server's rule). */
  minRepeats: number;
};

/**
 * What kinds of mistake were made, most common first, each with real examples
 * — the kinds are worked out from the answers and can be wrong about a single
 * one, so the examples are what to trust. Then the words mixed up with each
 * other in the choice exercises.
 *
 * Every kind is counted, but only mistakes made at least `minRepeats` times
 * are listed as examples or mix-ups (the server leaves the rest out): a list
 * of one-off slips is too long to read and says little. What a kind means is
 * behind its "?" button rather than under every bar.
 */
export default function MistakeList({ mistakes, confusions, forClass = false, minRepeats }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const total = mistakes.reduce((sum, item) => sum + item.count, 0);
  const top = Math.max(1, ...mistakes.map((item) => item.count));

  return (
    <View style={styles.wrapper}>
      {mistakes.length === 0 ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('stats.noMistakes')}</Text>
      ) : (
        mistakes.map((item) => {
          const keys = NAMES[item.kind];
          return (
            <View key={item.kind} style={styles.row}>
              <View style={styles.rowHead}>
                <KindName name={mistakeName(item.kind, t)} hint={keys ? t(keys[1]) : null} />
                <Text style={[styles.count, { color: palette.text }]}>
                  {item.count}× · {percent(item.count / total, language)}
                  {forClass ? ` · ${t('stats.studentsCount', { count: item.students })}` : ''}
                </Text>
              </View>
              <View style={[styles.track, { backgroundColor: palette.surfaceAlt }]}>
                <View
                  style={[styles.bar, { width: `${(item.count / top) * 100}%`, backgroundColor: palette.primary }]}
                />
              </View>
              {item.examples.length ? (
                <View style={styles.examples}>
                  {item.examples.map((example, index) => (
                    <View
                      key={index}
                      style={[styles.example, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}
                    >
                      <Text style={[styles.exampleText, { color: palette.text }]}>
                        <Text style={styles.strong}>{example.given || '—'}</Text>
                        {'  '}
                        {t('stats.insteadOf')} {example.expected}
                        {example.word !== example.expected ? ` (${example.word})` : ''}
                        {example.count > 1 ? `  ${example.count}×` : ''}
                      </Text>
                    </View>
                  ))}
                </View>
              ) : null}
            </View>
          );
        })
      )}

      {confusions.length ? (
        <View style={styles.confusions}>
          <Text style={[styles.subtitle, { color: palette.text }]}>{t('stats.confusionsTitle')}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('stats.confusionsHint', { min: minRepeats })}</Text>
          {confusions.map((item) => (
            <View
              key={`${item.word}|${item.confused_with}`}
              style={[styles.confusion, { borderColor: palette.border }]}
            >
              <Text style={[styles.pair, { color: palette.text }]}>
                {item.word} → {item.confused_with}
              </Text>
              <Text style={[styles.muted, styles.grow, { color: palette.textMuted }]}>
                {mistakeName(item.kind, t)}
                {forClass ? ` · ${t('stats.studentsCount', { count: item.students })}` : ''}
              </Text>
              <Text style={[styles.count, { color: palette.text }]}>{item.count}×</Text>
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
}

/**
 * A kind's name with a "?" that shows what it means when clicked or tapped,
 * until clicked again.
 *
 * Not on hover: the hint opens below and pushes the row's layout, so the
 * button moved out from under a mouse at its edge, the hint closed, the button
 * moved back, and it flickered open and shut. Hovering now only tints the
 * button's border, which moves nothing.
 */
function KindName({ name, hint }: { name: string; hint: string | null }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const shown = Boolean(hint) && open;

  return (
    <View style={styles.nameBlock}>
      <View style={styles.nameRow}>
        <Text style={[styles.name, { color: palette.text }]}>{name}</Text>
        {hint ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t('stats.whatIs', { name })}
            accessibilityState={{ expanded: open }}
            accessibilityHint={hint}
            onPress={() => setOpen(!open)}
            hitSlop={8}
            style={({ hovered }: any) => [
              styles.hintButton,
              {
                borderColor: shown || hovered ? palette.primary : palette.border,
                backgroundColor: shown ? palette.primarySoft : palette.surface,
              },
            ]}
          >
            <Text style={[styles.hintMark, { color: palette.primary }]}>?</Text>
          </Pressable>
        ) : null}
      </View>
      {shown ? <Text style={[styles.muted, { color: palette.textMuted }]}>{hint}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.xl },
  row: { gap: spacing.xs },
  rowHead: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md, flexWrap: 'wrap' },
  nameBlock: { flexShrink: 1, gap: 2 },
  nameRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  hintButton: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  hintMark: { fontSize: 13, fontWeight: '800', lineHeight: 16 },
  name: { fontSize: 15, fontWeight: '700' },
  count: { fontSize: 13, fontWeight: '600', fontVariant: ['tabular-nums'] },
  track: { height: 8, borderRadius: 4, overflow: 'hidden' },
  bar: { height: 8, borderRadius: 4 },
  muted: { fontSize: 13, lineHeight: 19 },
  examples: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, marginTop: spacing.xs },
  // On a phone a long example wraps inside its chip instead of leaving the card.
  example: {
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.sm,
    paddingVertical: 4,
    maxWidth: '100%',
  },
  exampleText: { fontSize: 14, flexShrink: 1 },
  strong: { fontWeight: '700' },
  confusions: { gap: spacing.sm },
  subtitle: { fontSize: 16, fontWeight: '700' },
  confusion: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: spacing.md,
    borderTopWidth: 1,
    paddingTop: spacing.sm,
    flexWrap: 'wrap',
  },
  pair: { fontSize: 17, fontWeight: '600' },
  grow: { flex: 1 },
});
