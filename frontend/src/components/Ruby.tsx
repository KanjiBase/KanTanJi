import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useScript } from '../context/ScriptContext';
import { useTheme } from '../theme';
import type { RubySegment } from '../types';

type Props = {
  segments: RubySegment[];
  /** Font size of the word itself; furigana scales with it. */
  size?: number;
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
};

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
  showRuby = true,
  color,
  selectable = true,
  reserveEmpty = true,
  asWritten = false,
}: Props) {
  const { palette } = useTheme();
  const { write } = useScript();
  const shown = asWritten ? segments : write(segments);
  const rubySize = Math.max(11, Math.round(size * 0.34));
  const rubyLine = reserveEmpty || shown.some((segment) => segment.ruby);

  return (
    <View style={styles.row}>
      {shown.map((segment, index) => (
        <View key={`${segment.text}-${index}`} style={styles.segment}>
          {rubyLine ? (
          <Text
            style={[
              styles.ruby,
              {
                fontSize: rubySize,
                lineHeight: rubySize + 4,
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
            style={[
              styles.base,
              { fontSize: size, lineHeight: size * 1.2, color: color ?? palette.text },
            ]}
            selectable={selectable}
            testID="ruby-base"
          >
            {segment.text}
          </Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    justifyContent: 'center',
  },
  segment: {
    alignItems: 'center',
  },
  ruby: {
    fontWeight: '500',
  },
  base: {
    fontWeight: '600',
  },
});
