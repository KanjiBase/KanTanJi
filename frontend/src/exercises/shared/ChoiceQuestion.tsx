import React from 'react';
import { StyleSheet, View } from 'react-native';

import AnswerOption, { type AnswerState } from '../../components/AnswerOption';
import { useResponsive } from '../../hooks/useResponsive';
import { spacing } from '../../theme';
import Prompt from './Prompt';
import type { QuestionProps } from './types';

const OPTION_BADGES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

type Props = QuestionProps & {
  task: string;
  /** Whose furigana `rubyShown` is about; `null` when furigana would be the answer. */
  rubyOn: 'prompt' | 'options' | null;
};

/** A prompt and options to pick from. */
export default function ChoiceQuestion({
  task,
  rubyOn,
  question,
  result,
  submitting,
  rubyShown,
  rubyToggle,
  onAnswer,
  test,
}: Props) {
  const { optionColumns } = useResponsive();
  const picked = test?.draft && 'optionId' in test.draft ? test.draft.optionId : undefined;

  //-- While a test is being sat, the only thing an option knows is whether it
  //-- is the one picked. Correctness arrives with the marks, not before.
  const stateFor = (optionId: string): AnswerState => {
    if (!result) return test && optionId === picked ? 'selected' : 'idle';
    if (optionId === result.correct_option_id) return 'revealed';
    if (optionId === result.selected_option_id) return 'incorrect';
    return 'muted';
  };

  return (
    <>
      <Prompt task={task} question={question} showRuby={rubyOn === 'prompt' && rubyShown}>
        {rubyToggle}
      </Prompt>
      <View style={[styles.options, optionColumns === 2 && styles.grid]}>
        {question.options.map((option, position) => (
          <View key={option.id} style={optionColumns === 2 ? styles.half : styles.full}>
            <AnswerOption
              label={option.text}
              badge={OPTION_BADGES[position] ?? String(position + 1)}
              state={stateFor(option.id)}
              segments={option.segments}
              showReading={rubyOn === 'options' && rubyShown}
              // A test lets you change your mind right up until you hand in.
              disabled={(result !== null && !test) || submitting}
              onPress={() => onAnswer({ optionId: option.id })}
            />
          </View>
        ))}
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  options: { gap: spacing.md },
  grid: { flexDirection: 'row', flexWrap: 'wrap' },
  full: { width: '100%' },
  half: { flexGrow: 1, flexBasis: '45%' },
});
