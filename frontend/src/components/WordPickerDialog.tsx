import React from 'react';
import { StyleSheet, Text } from 'react-native';

import { useI18n } from '../i18n';
import { useTheme } from '../theme';
import type { KanjiEntry, VocabItem } from '../types';
import Button from './Button';
import Dialog from './Dialog';
import WordChecklist from './WordChecklist';

type Props = {
  /** The kanji whose words are open; null when closed. */
  entry: KanjiEntry | null;
  isSelected: (item: VocabItem) => boolean;
  onToggleWord: (item: VocabItem) => void;
  /** Take all of its words, or drop them all. */
  onToggleAll: () => void;
  onClose: () => void;
};

/** A kanji's words in the deck builder, to pick one by one. */
export default function WordPickerDialog({ entry, isSelected, onToggleWord, onToggleAll, onClose }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const words = entry?.vocab ?? [];
  const picked = words.filter(isSelected).length;
  const readings = entry ? [...entry.onyomi, ...entry.kunyomi].join(' · ') : '';

  return (
    <Dialog
      visible={entry !== null}
      title={entry?.kanji ?? ''}
      subtitle={readings || undefined}
      onClose={onClose}
      footer={
        <>
          <Button
            label={picked === words.length ? t('decks.pickNone') : t('decks.pickAll')}
            variant="ghost"
            onPress={onToggleAll}
          />
          <Button label={t('common.close')} onPress={onClose} />
        </>
      }
    >
      <Text style={[styles.count, { color: palette.textMuted }]}>
        {t('decks.wordCount', { count: picked, total: words.length })}
      </Text>
      <WordChecklist words={words} isSelected={isSelected} onToggle={onToggleWord} />
    </Dialog>
  );
}

const styles = StyleSheet.create({
  count: { fontSize: 13 },
});
