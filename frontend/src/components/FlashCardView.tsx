import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { refOf } from '../exercises/items';
import { kanjiMeaning } from '../exercises/cards';
import { useScript } from '../context/ScriptContext';
import { useI18n } from '../i18n';
import { kanjibaseKanjiUrl, kanjibaseWordUrl } from '../lib/kanjibase';
import { meaningOf } from '../lib/meaning';
import { aboutWord } from '../lib/wordAbout';
import type { FlashCard } from '../offline/cards';
import { spacing, useTheme } from '../theme';
import AboutWordCard from './AboutWordCard';
import Card from './Card';
import DrawingPad from './DrawingPad';
import KanjiBaseLink from './KanjiBaseLink';
import Ruby from './Ruby';
import StarButton from './StarButton';

type Props = { card: FlashCard; revealed: boolean; /** What is drawn is whole. */ onDrawn(): void };

/** Both sides of a flash card: a word or a kanji, whichever side comes first. */
export default function FlashCardView({ card: { item, exercise, outline }, revealed, onDrawn }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [showReading, setShowReading] = useState(false);

  const isWord = item.type === 'word';
  const meaning = isWord ? meaningOf(item.word, meaningLanguage) : kanjiMeaning(item.entry, meaningLanguage);
  const { write } = useScript();
  const segments = isWord ? write(item.word.segments) : [{ text: item.entry.kanji, ruby: null }];
  const surface = isWord ? item.word.surface : item.entry.kanji;
  const about = aboutWord(isWord ? item.word : item.entry, meaningLanguage);
  const url = isWord
    ? item.word.kb_entity_id && kanjibaseWordUrl(item.word.kb_entity_id)
    : kanjibaseKanjiUrl(item.entry.kanji);
  const showsItem = exercise.front === 'item' || revealed;
  const showsMeaning = exercise.front === 'meaning' || revealed;
  const hasRuby = segments.some((segment) => segment.ruby);
  const ask = exercise.drawn ? 'review.draw' : exercise.front === 'item' ? 'review.recallItem' : isWord ? 'review.recallWord' : 'review.recallKanji';
  const muted = { color: palette.textMuted };

  return (
    <>
      <Card>
        <View style={styles.face}>
          {/* Only once turned over: its name would give the answer away. */}
          {revealed ? (
            <View style={styles.link}>
              <StarButton item={refOf(item)} name={surface} />
              {url ? <KanjiBaseLink url={url} label={t('kanjibase.open', { word: surface })} /> : null}
            </View>
          ) : null}
          <Text style={[styles.ask, muted]}>{t(ask)}</Text>
          {/* Its place is kept, so turning the card over moves nothing above the answer. */}
          {exercise.drawn ? null : <View
            style={{ opacity: showsItem ? 1 : 0 }}
            aria-hidden={!showsItem}
            importantForAccessibility={showsItem ? 'auto' : 'no-hide-descendants'}
          >
            {showsItem ? (
              <Pressable
                disabled={revealed || !hasRuby}
                accessibilityRole={revealed || !hasRuby ? undefined : 'button'}
                accessibilityHint={t('review.tapForReading')}
                onPress={() => setShowReading((shown) => !shown)}
              >
                <Ruby segments={segments} size={isWord ? 52 : 84} showRuby={revealed || showReading} selectable={revealed} reserveEmpty={hasRuby} asWritten />
              </Pressable>
            ) : (
              <Text style={styles.blank}>{' '}</Text>
            )}
          </View>}
          {showsItem && hasRuby && !revealed ? <Text style={[styles.hint, muted]}>{t('review.tapForReading')}</Text> : null}
          {showsMeaning ? (
            <Text testID="card-meaning" style={[styles.meaning, { color: palette.text }]}>{meaning}</Text>
          ) : null}
          {exercise.drawn ? (
            <DrawingPad character={surface} outline={outline ?? true} revealed={revealed} onDrawn={onDrawn} />
          ) : null}
          {revealed && !isWord ? (
            <View style={styles.readings}>
              {([['review.onyomi', item.entry.onyomi], ['review.kunyomi', item.entry.kunyomi]] as const).map(([label, readings]) =>
                readings.length ? (
                  <Text key={label} style={[styles.reading, { color: palette.text }]}>
                    <Text style={muted}>{`${t(label)}: `}</Text>
                    {readings.join('、')}
                  </Text>
                ) : null,
              )}
            </View>
          ) : null}
        </View>
      </Card>
      {revealed && about ? <AboutWordCard about={about} /> : null}
    </>
  );
}

const styles = StyleSheet.create({
  face: { alignItems: 'center', gap: spacing.lg, minHeight: 280, paddingTop: spacing.lg },
  link: { position: 'absolute', top: 0, right: 0, zIndex: 2, flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  ask: { fontSize: 14, textAlign: 'center' },
  blank: { fontSize: 52, lineHeight: 84 },
  hint: { fontSize: 13 },
  meaning: { fontSize: 24, lineHeight: 32, fontWeight: '600', textAlign: 'center' },
  readings: { alignItems: 'center', gap: spacing.xs },
  reading: { fontSize: 17, lineHeight: 26, textAlign: 'center' },
});
