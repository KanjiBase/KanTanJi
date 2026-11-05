import React, { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import * as teaching from '../api/teaching';
import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';
import Button from './Button';
import Checkbox from './Checkbox';
import RegexGuide from './RegexGuide';
import TextField from './TextField';

type Props = {
  question: teaching.QuestionDraft;
  onChange: (patch: Partial<teaching.QuestionDraft>) => void;
  busy: boolean;
};

/** How long typing must pause before the server is asked again. */
const PREVIEW_DELAY_MS = 400;

/**
 * The answer half of a typed test question: the model answer, its kana form,
 * further accepted answers (plain or regular expressions), and a box to try
 * an answer in.
 *
 * Everything that needs judging (the kana form, whether a pattern compiles,
 * how an answer scores) is asked of the server, which grades with the same
 * code that marks a handed-in paper. A JavaScript regular expression would
 * not always agree with Python's.
 */
export default function TypedAnswerFields({ question, onChange, busy }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();

  const [sample, setSample] = useState('');
  const [preview, setPreview] = useState<teaching.AnswerPreview | null>(null);
  // A kana form the teacher typed is theirs until the model answer changes;
  // otherwise the server's is filled in. A saved form counts as typed.
  const [kanaEdited, setKanaEdited] = useState(question.kana_answer !== null);
  const lastExpected = useRef(question.expected_text);

  const expected = question.expected_text ?? '';
  const accepted = question.accepted_answers;

  useEffect(() => {
    if (lastExpected.current !== question.expected_text) {
      lastExpected.current = question.expected_text;
      setKanaEdited(false);
    }
  }, [question.expected_text]);

  const needsServer =
    expected.trim() !== '' &&
    (question.accept_kana || accepted.some((row) => row.is_pattern) || sample.trim() !== '');
  const kanaSent = question.accept_kana && kanaEdited ? question.kana_answer : null;

  useEffect(() => {
    if (!needsServer) {
      setPreview(null);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      teaching
        .previewAnswer(
          {
            expected_text: expected,
            accept_kana: question.accept_kana,
            kana_answer: kanaSent,
            accepted_answers: accepted,
            sample: sample.trim() ? sample : undefined,
          },
          controller.signal,
        )
        .then((result) => {
          if (!controller.signal.aborted) setPreview(result);
        })
        // A preview is a convenience: saving checks everything again.
        .catch(() => undefined);
    }, PREVIEW_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
    // `accepted` is compared by content, not identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [needsServer, expected, question.accept_kana, kanaSent, JSON.stringify(accepted), sample]);

  // Fill the kana form in from the server until the teacher writes their own.
  const serverKana = preview?.kana_form ?? null;
  useEffect(() => {
    if (question.accept_kana && !kanaEdited && serverKana !== null && serverKana !== question.kana_answer) {
      onChange({ kana_answer: serverKana });
    }
  }, [question.accept_kana, kanaEdited, serverKana, question.kana_answer, onChange]);

  const toggleKana = () => {
    const accept = !question.accept_kana;
    setKanaEdited(false);
    onChange({ accept_kana: accept, kana_answer: accept ? serverKana : null });
  };

  const patchRow = (index: number, patch: Partial<teaching.AnswerPreviewInput['accepted_answers'][number]>) =>
    onChange({
      accepted_answers: accepted.map((row, position) => (position === index ? { ...row, ...patch } : row)),
    });

  const problemFor = (index: number) =>
    preview?.pattern_problems.find((problem) => problem.index === index)?.message ?? null;

  const verdict = (() => {
    const graded = preview?.sample;
    if (!sample.trim() || !graded) return null;
    if (graded.credit >= 1) {
      const n = (graded.matched_index ?? 0) + 1;
      return graded.matched_by === 'model'
        ? t('tests.tryMatchesModel')
        : graded.matched_by === 'kana'
          ? t('tests.tryMatchesKana')
          : graded.matched_by === 'pattern'
            ? t('tests.tryMatchesPattern', { n })
            : t('tests.tryMatchesAnswer', { n });
    }
    if (graded.credit > 0) return t('tests.tryHalf', { answer: graded.compared_with });
    return t('tests.tryNone');
  })();

  return (
    <View style={styles.wrapper}>
      <TextField
        label={t('tests.expected')}
        value={expected}
        onChangeText={(value) => onChange({ expected_text: value })}
        placeholder={t('tests.expectedPlaceholder')}
        editable={!busy}
      />
      {/* Mirrors `typed_input_for` on the server: the box a student gets. */}
      <Text style={[styles.hint, { color: palette.textMuted }]}>
        {/[a-z]/i.test(expected.normalize('NFKC')) ? t('tests.inputText') : t('tests.inputKana')}
      </Text>

      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: question.accept_kana }}
        onPress={toggleKana}
        disabled={busy}
        style={styles.tickRow}
      >
        <Checkbox state={question.accept_kana ? 'checked' : 'unchecked'} size={20} />
        <Text style={[styles.tickLabel, { color: palette.text }]}>{t('tests.acceptKana')}</Text>
      </Pressable>
      {question.accept_kana ? (
        preview && !preview.has_kanji ? (
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('tests.kanaNoKanji')}</Text>
        ) : (
          <View style={styles.indented}>
            <TextField
              label={t('tests.kanaForm')}
              value={question.kana_answer ?? ''}
              onChangeText={(value) => {
                setKanaEdited(true);
                onChange({ kana_answer: value });
              }}
              placeholder={t('tests.kanaFormPlaceholder')}
              editable={!busy}
            />
            {preview && preview.unknown.length > 0 && !kanaEdited ? (
              <Text style={[styles.hint, { color: palette.danger }]}>
                {t('tests.kanaUnknown', { kanji: preview.unknown.join('、') })}
              </Text>
            ) : null}
            {preview && preview.guessed.length > 0 && !kanaEdited ? (
              <Text style={[styles.hint, { color: palette.textMuted }]}>
                {t('tests.kanaGuessed', {
                  guesses: preview.guessed
                    .map((item) => `${item.character} → ${item.reading}`)
                    .join(', '),
                })}
              </Text>
            ) : null}
          </View>
        )
      ) : null}

      <View style={styles.field}>
        <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>{t('tests.alsoAccept')}</Text>
        {accepted.map((row, index) => (
          <View key={index} style={styles.row}>
            <View style={styles.grow}>
              <TextField
                label=""
                value={row.text}
                onChangeText={(value) => patchRow(index, { text: value })}
                placeholder={
                  row.is_pattern ? t('tests.patternPlaceholder') : t('tests.alsoAcceptPlaceholder')
                }
                autoCapitalize="none"
                autoCorrect={false}
                errorText={row.is_pattern ? problemFor(index) : null}
                editable={!busy}
              />
            </View>
            <Pressable
              accessibilityRole="checkbox"
              accessibilityState={{ checked: row.is_pattern }}
              accessibilityLabel={t('tests.isPattern')}
              onPress={() => patchRow(index, { is_pattern: !row.is_pattern })}
              disabled={busy}
              style={styles.patternTick}
            >
              <Checkbox state={row.is_pattern ? 'checked' : 'unchecked'} size={18} />
              <Text style={[styles.patternLabel, { color: palette.textMuted }]}>
                {t('tests.isPattern')}
              </Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('tests.removeAnswer')}
              onPress={() => onChange({ accepted_answers: accepted.filter((_, i) => i !== index) })}
            >
              <Text style={[styles.remove, { color: palette.danger }]}>×</Text>
            </Pressable>
          </View>
        ))}
        <Button
          label={t('tests.addAnswer')}
          variant="ghost"
          onPress={() =>
            onChange({ accepted_answers: [...accepted, { text: '', is_pattern: false }] })
          }
        />
        <Text style={[styles.hint, { color: palette.textMuted }]}>{t('tests.expectedHint')}</Text>
        <RegexGuide />
      </View>

      <View style={styles.field}>
        <TextField
          label={t('tests.tryAnswer')}
          value={sample}
          onChangeText={setSample}
          placeholder={t('tests.tryAnswerPlaceholder')}
          autoCapitalize="none"
          autoCorrect={false}
        />
        {verdict ? (
          <Text
            style={[
              styles.verdict,
              {
                color:
                  (preview?.sample?.credit ?? 0) >= 1
                    ? palette.success
                    : (preview?.sample?.credit ?? 0) > 0
                      ? palette.text
                      : palette.danger,
              },
            ]}
          >
            {verdict}
          </Text>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.lg },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  tickRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, alignSelf: 'flex-start' },
  tickLabel: { fontSize: 15, fontWeight: '600' },
  indented: { gap: spacing.sm, paddingLeft: spacing.xl },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  grow: { flexGrow: 1, flexShrink: 1 },
  patternTick: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, padding: spacing.xs },
  patternLabel: { fontSize: 13, fontWeight: '600' },
  remove: { fontSize: 22, fontWeight: '700', paddingHorizontal: spacing.sm },
  hint: { fontSize: 13, lineHeight: 19 },
  verdict: { fontSize: 15, fontWeight: '600' },
});
