import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { analyzeText } from '../api/analyze';
import { ApiError } from '../api/client';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import FuriganaToken from '../components/FuriganaToken';
import HelpButton from '../components/HelpButton';
import Screen from '../components/Screen';
import { useNetwork } from '../context/NetworkContext';
import { useResponsive } from '../hooks/useResponsive';
import { useI18n } from '../i18n';
import { analyzeOffline } from '../offline/analyzer';
import { offlineDecks } from '../offline/cache';
import { radius, spacing, useTheme } from '../theme';
import type { AnalyzeResult, AnalyzedToken } from '../types';

const SAMPLE = '山田先生は大学で日本文学を教えます。一年生の学生は先月から花見に行きました。';

type Props = { title?: string; text?: string };

/** Japanese text with furigana and meanings to tap: pasted by the reader, or given by a class (`text`). */
export default function ReaderScreen({ title, text: given }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isOnline } = useNetwork();
  const { isWide } = useResponsive();

  const [text, setText] = useState(given ?? '');
  const [result, setResult] = useState<AnalyzeResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  //-- Which tokens have had their furigana revealed, by position in the list.
  const [revealed, setRevealed] = useState<Set<number>>(new Set());
  const [selected, setSelected] = useState<AnalyzedToken | null>(null);

  const annotatable = useMemo(
    () => (result?.tokens ?? []).filter((token) => token.kind !== 'text' && token.known).length,
    [result],
  );
  const allRevealed = result !== null && revealed.size >= annotatable && annotatable > 0;

  const analyze = async (input?: string) => {
    const source = (input ?? text).trim();
    if (!source) {
      setError(t('reader.needText'));
      return;
    }
    setError(null);
    setAnalyzing(true);
    try {
      // Offline the dictionary is whatever decks were saved to the device.
      let analysis: AnalyzeResult;
      if (isOnline) {
        analysis = await analyzeText(source, undefined, meaningLanguage);
      } else {
        const decks = await offlineDecks();
        if (decks.length === 0) throw new ApiError(t('offline.noSavedDeck'), 0);
        analysis = analyzeOffline(source, decks, meaningLanguage);
      }
      setResult(analysis);
      setRevealed(new Set());
      setSelected(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('reader.failed'));
    } finally {
      setAnalyzing(false);
    }
  };

  useEffect(() => {
    if (given) void analyze(given);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [given]);

  const toggleToken = (index: number, token: AnalyzedToken) => {
    setSelected(token);
    setRevealed((current) => {
      const next = new Set(current);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  const revealAll = () => {
    if (!result) return;
    setRevealed(
      allRevealed
        ? new Set()
        : new Set(
            result.tokens
              .map((token, index) => (token.kind !== 'text' && token.known ? index : -1))
              .filter((index) => index >= 0),
          ),
    );
  };

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{given ? title : t('reader.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {t(given ? 'reader.tapHint' : 'reader.subtitle')}
        </Text>
      </View>

      {given ? null : (
      <Card>
        <View style={styles.form}>
          <View>
          <TextInput
            value={text}
            onChangeText={setText}
            multiline
            numberOfLines={5}
            placeholder={t('reader.placeholder')}
            placeholderTextColor={palette.textMuted}
            accessibilityLabel="Japanese text to analyse"
            style={[
              styles.input,
              {
                backgroundColor: palette.surfaceAlt,
                borderColor: palette.border,
                color: palette.text,
              },
            ]}
          />
          {/* A sample text, for someone who has none to hand — tucked into
              the corner as a hint, so it does not compete with Analyse. */}
          <HelpButton
            label={t('reader.example')}
            hint={t('reader.exampleHint')}
            onPress={() => {
              setText(SAMPLE);
              void analyze(SAMPLE);
            }}
          />
          </View>
          <View style={styles.formActions}>
            <Button
              label={t('reader.analyse')}
              onPress={() => analyze()}
              loading={analyzing}
              fullWidth={!isWide}
            />
          </View>
        </View>
      </Card>
      )}
      {given && analyzing ? <ActivityIndicator color={palette.primary} /> : null}

      {error ? <Banner tone="error">{error}</Banner> : null}

      {result ? (
        <>
          <View style={styles.statsRow}>
            <Stat label={t('reader.statKanji')} value={result.total_kanji} />
            <Stat label={t('reader.statDistinct')} value={result.distinct_kanji} />
            <Stat label={t('reader.statWords')} value={result.matched_words} />
            <Stat label={t('reader.statUnknown')} value={result.unknown_kanji} />
          </View>

          <Card>
            <View style={styles.readerHead}>
              <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('reader.yourText')}</Text>
              <Button
                label={allRevealed ? t('reader.hideAll') : t('reader.revealAll')}
                variant="ghost"
                onPress={revealAll}
              />
            </View>

            <View style={styles.passage}>
              {result.tokens.map((token, index) =>
                token.kind === 'text' ? (
                  <Text
                    key={index}
                    style={[styles.plain, { fontSize: isWide ? 24 : 20, color: palette.text }]}
                  >
                    {token.surface}
                  </Text>
                ) : (
                  <FuriganaToken
                    key={index}
                    token={token}
                    revealed={revealed.has(index)}
                    onPress={() => toggleToken(index, token)}
                    fontSize={isWide ? 24 : 20}
                  />
                ),
              )}
            </View>

            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t('reader.tapHint')}
            </Text>
          </Card>

          {selected ? (
            <Card>
              <View style={styles.detail}>
                <Text style={[styles.detailWord, { color: palette.text }]}>{selected.surface}</Text>
                <Text style={[styles.detailReading, { color: palette.primary }]}>
                  {selected.reading ?? t('reader.noReading')}
                </Text>
                {selected.imi ? (
                  <Text style={[styles.muted, { color: palette.textMuted }]}>{selected.imi}</Text>
                ) : null}
                {selected.candidates.length > 1 ? (
                  <View style={styles.candidates}>
                    <Text style={[styles.candidateLabel, { color: palette.textMuted }]}>
                      {selected.kind === 'word' ? t('reader.alsoRead') : t('reader.readings')}
                    </Text>
                    <View style={styles.chips}>
                      {selected.candidates.map((candidate, index) => (
                        <View
                          key={`${candidate.reading}-${index}`}
                          style={[styles.chip, { backgroundColor: palette.surfaceAlt }]}
                        >
                          <Text style={[styles.chipText, { color: palette.text }]}>
                            {candidate.reading}
                          </Text>
                          {candidate.imi ? (
                            <Text style={[styles.chipMuted, { color: palette.textMuted }]}>
                              {candidate.imi}
                            </Text>
                          ) : null}
                        </View>
                      ))}
                    </View>
                  </View>
                ) : null}
              </View>
            </Card>
          ) : null}

          {result.kanji.length > 0 ? (
            <View style={styles.section}>
              <Text style={[styles.sectionTitle, { color: palette.text }]}>
                {t('reader.kanjiInText')}
              </Text>
              <View style={styles.kanjiGrid}>
                {result.kanji.map((entry) => (
                  <View
                    key={entry.character}
                    style={[
                      styles.kanjiCard,
                      {
                        backgroundColor: palette.surface,
                        borderColor: entry.known ? palette.border : palette.dangerSoft,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.kanjiGlyph,
                        { color: entry.known ? palette.text : palette.textMuted },
                      ]}
                    >
                      {entry.character}
                    </Text>
                    <View style={styles.kanjiText}>
                      {entry.known ? (
                        <>
                          <Text style={[styles.kanjiReading, { color: palette.text }]}>
                            {entry.onyomi.join(' · ') || '—'}
                          </Text>
                          <Text style={[styles.kanjiReading, { color: palette.textMuted }]}>
                            {entry.kunyomi.join(' · ') || '—'}
                          </Text>
                        </>
                      ) : (
                        <Text style={[styles.kanjiReading, { color: palette.textMuted }]}>
                          {t('reader.notInDecks')}
                        </Text>
                      )}
                      <Text style={[styles.kanjiCount, { color: palette.textMuted }]}>
                        ×{entry.occurrences}
                      </Text>
                    </View>
                  </View>
                ))}
              </View>
            </View>
          ) : null}
        </>
      ) : null}
    </Screen>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  const { palette } = useTheme();
  return (
    <View style={[styles.stat, { backgroundColor: palette.surface, borderColor: palette.border }]}>
      <Text style={[styles.statValue, { color: palette.text }]}>{value}</Text>
      <Text style={[styles.statLabel, { color: palette.textMuted }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  muted: { fontSize: 15, lineHeight: 22 },
  form: { gap: spacing.lg },
  input: {
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.lg,
    // Room for the "?" in the corner, so text never runs under it.
    paddingRight: spacing.lg + 36,
    fontSize: 17,
    minHeight: 130,
    textAlignVertical: 'top',
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: 'none' } as object }),
  },
  formActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  statsRow: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  stat: {
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    flexGrow: 1,
    flexBasis: 110,
  },
  statValue: { fontSize: 22, fontWeight: '700' },
  statLabel: { fontSize: 12, textTransform: 'uppercase', letterSpacing: 0.6 },
  readerHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    marginBottom: spacing.lg,
  },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  section: { gap: spacing.md },
  passage: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    rowGap: spacing.sm,
  },
  plain: { lineHeight: 34, alignSelf: 'flex-end', paddingBottom: 3 },
  hint: { fontSize: 13, lineHeight: 19, marginTop: spacing.lg },
  detail: { gap: spacing.sm },
  detailWord: { fontSize: 30, fontWeight: '700' },
  detailReading: { fontSize: 20, fontWeight: '600' },
  candidates: { gap: spacing.sm, marginTop: spacing.sm },
  candidateLabel: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    maxWidth: 320,
  },
  chipText: { fontSize: 16, fontWeight: '600' },
  chipMuted: { fontSize: 13 },
  kanjiGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  kanjiCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    flexGrow: 1,
    flexBasis: 200,
  },
  kanjiGlyph: { fontSize: 30, fontWeight: '700', minWidth: 36, textAlign: 'center' },
  kanjiText: { flexShrink: 1, flexGrow: 1 },
  kanjiReading: { fontSize: 13 },
  kanjiCount: { fontSize: 12 },
});
