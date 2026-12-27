import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useFuriganaShown } from '../context/FuriganaContext';

import { refOf } from '../exercises/items';
import { kanjiMeaning } from '../exercises/cards';
import { useScript } from '../context/ScriptContext';
import { useI18n } from '../i18n';
import { kanjibaseKanjiUrl } from '../lib/kanjibase';
import { headwordSize } from '../lib/layout';
import { meaningOf } from '../lib/meaning';
import { aboutWord } from '../lib/wordAbout';
import type { FlashCard } from '../offline/cards';
import { spacing, useTheme } from '../theme';
import { WordDetails } from './AboutWordCard';
import Card from './Card';
import DrawingPad from './DrawingPad';
import EditWordButton, { GuessedFurigana } from './EditWordButton';
import KanjiBaseLink from './KanjiBaseLink';
import RichText from './RichText';
import Ruby from './Ruby';
import StarButton from './StarButton';

type Props = { card: FlashCard; revealed: boolean; /** What is drawn is whole. */ onDrawn(): void };

/** Both sides of a flash card: a word or a kanji, whichever side comes first. */
export default function FlashCardView({ card: { item, exercise, outline }, revealed, onDrawn }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const furigana = useFuriganaShown();
  const [width, setWidth] = useState(0);

  const isWord = item.type === 'word';
  const meaning = isWord ? meaningOf(item.word, meaningLanguage) : kanjiMeaning(item.entry, meaningLanguage);
  const { write } = useScript();
  const segments = isWord ? write(item.word.segments) : [{ text: item.entry.kanji, ruby: null }];
  const surface = isWord ? item.word.surface : item.entry.kanji;
  const about = aboutWord(isWord ? item.word : item.entry, meaningLanguage);
  const showsItem = exercise.front === 'item' || revealed;
  const showsMeaning = exercise.front === 'meaning' || revealed;
  const hasRuby = segments.some((segment) => segment.ruby);
  const ask = exercise.drawn ? 'review.draw' : exercise.front === 'item' ? 'review.recallItem' : isWord ? 'review.recallWord' : 'review.recallKanji';
  const muted = { color: palette.textMuted };
  const largest = isWord ? 52 : 84;
  const size = width ? headwordSize(segments.map((segment) => segment.text).join(''), width, largest) : largest;

  return (
    <Card>
        <View style={styles.face} onLayout={(event) => setWidth(event.nativeEvent.layout.width)}>
          {/* Only once turned over: its name would give the answer away. */}
          {revealed ? (
            <View style={styles.link}>
              <StarButton item={refOf(item)} name={surface} />
              {isWord ? <EditWordButton word={item.word} /> : <KanjiBaseLink url={kanjibaseKanjiUrl(item.entry.kanji)} label={t('kanjibase.open', { name: surface })} />}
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
                disabled={!furigana.waits || !hasRuby}
                accessibilityRole={furigana.waits && hasRuby ? 'button' : undefined}
                accessibilityHint={t('review.tapForReading')}
                onPress={furigana.toggle}
              >
                <Ruby segments={segments} size={size} selectable={revealed} reserveEmpty={hasRuby} asWritten wrap={false} />
              </Pressable>
            ) : (
              <Text style={styles.blank}>{' '}</Text>
            )}
          </View>}
          {showsItem && hasRuby && furigana.waits && !furigana.shown ? <Text style={[styles.hint, muted]}>{t('review.tapForReading')}</Text> : null}
          {showsMeaning ? (
            <RichText testID="card-meaning" text={meaning} size={22} weight="600" align="center" />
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
          {revealed && isWord ? <GuessedFurigana word={item.word} /> : null}
          {revealed && about ? (
            <View style={[styles.details, { borderTopColor: palette.border }]}>
              <WordDetails about={about} />
            </View>
          ) : null}
        </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  face: { alignItems: 'center', gap: spacing.lg, minHeight: 280, paddingTop: spacing.lg },
  // Into the card's padding, clear of the word under them.
  link: { position: 'absolute', top: -spacing.md, right: -spacing.md, zIndex: 2, flexDirection: 'row', alignItems: 'center', gap: 2 },
  ask: { fontSize: 14, textAlign: 'center' },
  blank: { fontSize: 52, lineHeight: 84 },
  hint: { fontSize: 13 },
  readings: { alignItems: 'center', gap: spacing.xs },
  reading: { fontSize: 17, lineHeight: 26, textAlign: 'center' },
  details: { alignSelf: 'stretch', borderTopWidth: StyleSheet.hairlineWidth, paddingTop: spacing.md },
});
