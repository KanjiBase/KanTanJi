import React, { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n, type TranslationKey } from '../i18n';
import { radius, spacing, useTheme } from '../theme';

/** One line of the cheat sheet: the syntax, what it means, an example and what it accepts. */
const ROWS: { syntax: string; meaning: TranslationKey; pattern: string; accepts: string }[] = [
  { syntax: 'a|b', meaning: 'tests.regexOr', pattern: 'がくせい|学生', accepts: 'がくせい · 学生' },
  {
    syntax: '( )',
    meaning: 'tests.regexGroup',
    pattern: '(がく|学)(せい|生)',
    accepts: 'がくせい · 学生 · 学せい · がく生',
  },
  { syntax: '?', meaning: 'tests.regexOptional', pattern: 'colou?r', accepts: 'color · colour' },
  { syntax: '[ ]', meaning: 'tests.regexOneOf', pattern: 'first[- ]?year', accepts: 'first-year · first year · firstyear' },
  { syntax: '*  +', meaning: 'tests.regexRepeat', pattern: 'すごー*い', accepts: 'すごい · すごーい · すごーーい' },
  { syntax: '.', meaning: 'tests.regexAny', pattern: 'たべ.', accepts: 'たべる · たべた' },
  { syntax: '\\', meaning: 'tests.regexLiteral', pattern: 'why\\?', accepts: 'why?' },
];

const MONO = Platform.select({ web: 'ui-monospace, Menlo, Consolas, monospace', default: 'monospace' });

/**
 * A folded cheat sheet for the "Regex" tick on a typed question's extra
 * answers. Teachers are rarely programmers, so it explains the handful of
 * symbols worth knowing with examples in Japanese, and says how the server
 * matches: the whole answer, case ignored, katakana and hiragana told apart.
 */
export default function RegexGuide() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);

  return (
    <View style={styles.wrapper}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        onPress={() => setOpen((value) => !value)}
        style={styles.toggle}
      >
        <Text style={[styles.toggleText, { color: palette.primary }]}>
          {open ? '▾' : '▸'} {t('tests.regexGuideToggle')}
        </Text>
      </Pressable>

      {open ? (
        <View style={[styles.panel, { backgroundColor: palette.surfaceAlt, borderColor: palette.border }]}>
          <Text style={[styles.text, { color: palette.text }]}>{t('tests.regexIntro')}</Text>

          <View style={styles.table}>
            {ROWS.map((row) => (
              <View key={row.syntax} style={[styles.row, { borderTopColor: palette.border }]}>
                <Text style={[styles.syntax, { color: palette.primary }]}>{row.syntax}</Text>
                <View style={styles.rowText}>
                  <Text style={[styles.text, { color: palette.text }]}>{t(row.meaning)}</Text>
                  <Text style={[styles.example, { color: palette.textMuted }]}>
                    <Text style={[styles.code, { color: palette.text }]}>{row.pattern}</Text>
                    {'  →  '}
                    {row.accepts}
                  </Text>
                </View>
              </View>
            ))}
          </View>

          <Text style={[styles.heading, { color: palette.text }]}>{t('tests.regexTipsTitle')}</Text>
          {(['tests.regexTipWhole', 'tests.regexTipAnything', 'tests.regexTipNoHalf', 'tests.regexTipTry'] as const).map(
            (key) => (
              <Text key={key} style={[styles.text, { color: palette.textMuted }]}>
                • {t(key)}
              </Text>
            ),
          )}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.sm },
  toggle: { alignSelf: 'flex-start', paddingVertical: spacing.xs },
  toggleText: { fontSize: 14, fontWeight: '700' },
  panel: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.sm },
  table: { gap: 0 },
  row: {
    flexDirection: 'row',
    gap: spacing.md,
    paddingVertical: spacing.sm,
    borderTopWidth: 1,
  },
  syntax: { width: 44, fontFamily: MONO, fontSize: 15, fontWeight: '700' },
  rowText: { flex: 1, minWidth: 0, gap: 2 },
  text: { fontSize: 14, lineHeight: 20 },
  example: { fontSize: 13, lineHeight: 19 },
  code: { fontFamily: MONO, fontSize: 13 },
  heading: { fontSize: 14, fontWeight: '700', marginTop: spacing.sm },
});
