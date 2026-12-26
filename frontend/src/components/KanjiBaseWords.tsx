import React, { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { useNetwork } from '../context/NetworkContext';
import { useWordLookup, type WordLookupState } from '../hooks/useWordLookup';
import { useI18n } from '../i18n';
import { foundMeaning, type FoundWord } from '../lib/words';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import OptionRow from './OptionRow';
import Ruby from './Ruby';
import TextField from './TextField';

type Props = {
  lookup: WordLookupState;
  /** The KanjiBase word the learner's is taken for. */
  match: FoundWord | null;
  onPick: (word: FoundWord | null) => void;
  choice: 'replace' | 'keep';
  onChoose: (choice: 'replace' | 'keep') => void;
};

/** What KanjiBase has for a word, whose text to take, and a search for when it was not found. */
export default function KanjiBaseWords({ lookup, match, onPick, choice, onChoose }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isOnline } = useNetwork();
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState('');
  const search = useWordLookup(searching ? query.trim() : '');

  if (lookup.status === 'loading') {
    return (
      <View style={styles.loading}>
        <ActivityIndicator size="small" color={palette.primary} />
        <Text style={[styles.hint, { color: palette.textMuted }]}>{t('addWord.lookingUp')}</Text>
      </View>
    );
  }

  const exact = lookup.words.filter((word) => word.exact);
  // One found by searching is listed with them, so it can be seen and let go.
  const offered = match && !exact.some((word) => word.kb_entity_id === match.kb_entity_id) ? [match, ...exact] : exact;
  const note =
    lookup.status === 'offline'
      ? t('addWord.offlineLookup')
      : lookup.status === 'unreachable'
        ? t('addWord.unreachable')
        : offered.length === 0
          ? t('addWord.notInKanjiBase')
          : null;

  return (
    <View style={[styles.box, { borderColor: palette.border }]}>
      <Text style={[styles.heading, { color: palette.textMuted }]}>{t('addWord.inKanjiBase')}</Text>
      {offered.map((word) => (
        <FoundWordRow
          key={word.kb_entity_id}
          word={word}
          selected={word.kb_entity_id === match?.kb_entity_id}
          onPress={() => onPick(word)}
        />
      ))}
      {offered.length > 0 ? (
        <Pressable accessibilityRole="radio" aria-checked={match === null} onPress={() => onPick(null)}>
          <Text style={[styles.none, { color: match === null ? palette.primary : palette.textMuted }]}>
            {t('addWord.noneOfThese')}
          </Text>
        </Pressable>
      ) : null}
      {match ? (
        <>
          <OptionRow
            size="sm"
            choices={[
              { value: 'replace', label: t('addWord.useTheirs') },
              { value: 'keep', label: t('addWord.keepMine') },
            ]}
            selected={choice}
            onSelect={onChoose}
          />
          {choice === 'keep' ? (
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('addWord.keepHint')}</Text>
          ) : null}
        </>
      ) : null}
      {note ? <Text style={[styles.hint, { color: palette.textMuted }]}>{note}</Text> : null}

      {match ? null : searching ? (
        <>
          <TextField
            value={query}
            onChangeText={setQuery}
            placeholder={t('addWord.searchHint')}
            accessibilityLabel={t('addWord.search')}
            autoCapitalize="none"
            autoCorrect={false}
            maxLength={64}
          />
          {search.status === 'loading' ? <ActivityIndicator size="small" color={palette.primary} /> : null}
          {search.words.map((word) => (
            <FoundWordRow
              key={word.kb_entity_id}
              word={word}
              selected={false}
              onPress={() => {
                onPick(word);
                setSearching(false);
                setQuery('');
              }}
            />
          ))}
          {search.words.length === 0 && search.status !== 'idle' && search.status !== 'loading' ? (
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t(search.status === 'unreachable' ? 'addWord.unreachable' : 'addWord.noResults')}
            </Text>
          ) : null}
        </>
      ) : (
        <View style={styles.row}>
          <Button
            size="sm"
            variant="secondary"
            label={t('addWord.search')}
            disabled={!isOnline}
            onPress={() => setSearching(true)}
          />
          {isOnline ? null : (
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('offline.needsConnection')}</Text>
          )}
        </View>
      )}
    </View>
  );
}

/** One word of KanjiBase, to be picked. */
export function FoundWordRow({ word, selected, onPress }: { word: FoundWord; selected: boolean; onPress: () => void }) {
  const { palette } = useTheme();
  const { meaningLanguage } = useI18n();
  const meaning = foundMeaning(word, meaningLanguage)?.text ?? '';
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={`${word.surface} (${word.reading}): ${meaning}`}
      aria-checked={selected}
      onPress={onPress}
      style={[
        styles.found,
        {
          backgroundColor: selected ? palette.primarySoft : palette.surfaceAlt,
          borderColor: selected ? palette.primary : palette.border,
        },
      ]}
    >
      <Ruby segments={word.segments} size={24} reserveEmpty={false} selectable={false} />
      <Text style={[styles.meaning, { color: palette.text }]}>{meaning}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  box: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.md },
  loading: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  heading: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  found: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  meaning: { fontSize: 15, lineHeight: 22, flexShrink: 1 },
  none: { fontSize: 14, fontWeight: '600', paddingVertical: spacing.xs },
  hint: { fontSize: 13, lineHeight: 19 },
});
