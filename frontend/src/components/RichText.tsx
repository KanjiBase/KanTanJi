import React, { useMemo } from 'react';
import { Text, type TextStyle } from 'react-native';

import { hasFurigana, parseRich } from '../lib/furigana';
import { useTheme } from '../theme';
import Ruby from './Ruby';

type Props = {
  /** Text from the data, which may carry furigana markup (`学校<がっこう>`). */
  text: string;
  size?: number;
  color?: string;
  weight?: TextStyle['fontWeight'];
  align?: 'center' | 'start';
  showRuby?: boolean;
  testID?: string;
};

/**
 * A text from the data (a meaning, a note, a translation, a field of an
 * imported card): plain, or with its furigana over the kanji where it has any.
 */
export default function RichText({ text, size = 15, color, weight = '400', align = 'start', showRuby = true, testID }: Props) {
  const { palette } = useTheme();
  const segments = useMemo(() => parseRich(text), [text]);
  if (!hasFurigana(segments)) {
    return (
      <Text
        testID={testID}
        style={{ fontSize: size, lineHeight: Math.round(size * 1.4), fontWeight: weight, color: color ?? palette.text, textAlign: align === 'center' ? 'center' : 'left' }}
      >
        {text}
      </Text>
    );
  }
  return <Ruby segments={segments} size={size} color={color} weight={weight} showRuby={showRuby} reserveEmpty={false} align={align} />;
}
