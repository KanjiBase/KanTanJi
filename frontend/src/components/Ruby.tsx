import React from 'react';
import { StyleSheet, Text, View, type TextStyle } from 'react-native';

import { useFuriganaShown } from '../context/FuriganaContext';
import { useScript } from '../context/ScriptContext';
import type { ShownSegment } from '../lib/script';
import { useTheme } from '../theme';
import type { RubySegment } from '../types';

type Props = {
  segments: RubySegment[];
  /** Font size of the word itself; furigana scales with it. */
  size?: number;
  /** Whether the furigana shows; by default as the `FuriganaArea` it is in says. */
  showRuby?: boolean;
  /** Colour of the word itself. Defaults to the text colour. */
  color?: string;
  /** Off inside a button, where selecting text would fight the tap. */
  selectable?: boolean;
  /**
   * Keep the furigana line even when the word has no furigana at all (a word
   * written in kana), so it lines up with words that do. Off for a word shown
   * on its own.
   */
  reserveEmpty?: boolean;
  /**
   * In kanji whatever the learner chose to see (`lib/script.ts`): where the
   * kanji is what is asked about, such as a word whose reading is the answer.
   */
  asWritten?: boolean;
  /** Where wrapped lines start: centred under a word, at the left in a sentence. */
  align?: 'center' | 'start';
  /** Off for one word, which stays on one line rather than breaking between its parts. */
  wrap?: boolean;
  /** Weight of the word itself: bold for a word, regular in running text. */
  weight?: TextStyle['fontWeight'];
};

/** Furigana size for a text size: small enough to sit close over its kanji. */
export const rubySizeOf = (size: number): number => Math.max(9, Math.round(size * 0.3));

/**
 * Renders a Japanese word with its furigana above the kanji, the way a textbook
 * prints it.
 *
 * Hidden furigana keeps its line — it is only made transparent — so showing or
 * hiding it never moves the word, or anything below it, on the screen.
 */
export default function Ruby({
  segments,
  size = 44,
  showRuby: shownHere,
  color,
  selectable = true,
  reserveEmpty = true,
  asWritten = false,
  align = 'center',
  wrap = true,
  weight = '600',
}: Props) {
  const { palette } = useTheme();
  const { write } = useScript();
  const area = useFuriganaShown();
  const showRuby = shownHere ?? area.shown;
  const shown: ShownSegment[] = asWritten ? segments : write(segments);
  const rubySize = rubySizeOf(size);
  const rubyLine = reserveEmpty || shown.some((segment) => segment.ruby);
  // Line boxes add leading above a glyph; the furigana is pulled down into it.
  const pull = -Math.round(size * 0.08);
  const standIn: TextStyle = {
    color: palette.textMuted,
    textDecorationLine: 'underline',
    textDecorationStyle: 'dotted',
    textDecorationColor: palette.textMuted,
  };

  return (
    <View
      style={[
        styles.row,
        { flexWrap: wrap ? 'wrap' : 'nowrap', justifyContent: align === 'center' ? 'center' : 'flex-start' },
      ]}
    >
      {shown.map((segment, index) => (
        <View key={`${segment.text}-${index}`} style={styles.segment}>
          {rubyLine ? (
          <Text
            style={[
              styles.ruby,
              {
                fontSize: rubySize,
                lineHeight: Math.round(rubySize * 1.15),
                marginBottom: pull,
                color: palette.textMuted,
                opacity: showRuby ? 1 : 0,
              },
            ]}
            numberOfLines={1}
            testID="ruby-reading"
            // Invisible text must not be read out either.
            accessibilityElementsHidden={!showRuby}
            importantForAccessibility={showRuby ? 'auto' : 'no-hide-descendants'}
            aria-hidden={!showRuby}
          >
            {segment.ruby ?? ' '}
          </Text>
          ) : null}
          <Text
            style={{ fontSize: size, lineHeight: Math.round(size * 1.2), fontWeight: weight, color: color ?? palette.text }}
            selectable={selectable}
            testID="ruby-base"
          >
            {segment.spans?.some((span) => span.standIn)
              ? segment.spans.map((span, at) => (
                  <Text key={at} style={span.standIn ? standIn : undefined}>{span.text}</Text>
                ))
              : segment.text}
          </Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'flex-end',
  },
  segment: {
    alignItems: 'center',
  },
  ruby: {
    fontWeight: '500',
  },
});
