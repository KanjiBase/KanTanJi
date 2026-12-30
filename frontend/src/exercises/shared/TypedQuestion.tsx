import React from 'react';

import ReadingInput from '../../components/ReadingInput';
import Prompt from './Prompt';
import type { QuestionProps } from './types';

type Props = QuestionProps & {
  task: string;
  placeholder?: string;
};

/** A prompt and a box to type the answer in. */
export default function TypedQuestion({ task, placeholder, question, result, submitting, onAnswer, test }: Props) {
  const draft = test?.draft && 'text' in test.draft ? test.draft.text : '';
  return (
    <>
      <Prompt task={task} question={question} />
      {result ? null : (
        <ReadingInput
          // A fresh box for every question, with the cursor already in it:
          // practice can be typed answer after answer without reaching for
          // the mouse. Keyed by question so a test, which keeps the box
          // between typed questions, focuses it on each one as well.
          key={question.id}
          autoFocus
          // In a test the box is a draft: it keeps what was typed so coming
          // back to a question shows your answer, and there is no per-question
          // submit — the whole paper goes in at the end.
          value={test ? draft : undefined}
          onChange={test ? (text) => onAnswer({ text }) : undefined}
          onSubmit={test ? () => undefined : (text) => onAnswer({ text })}
          hideSubmit={Boolean(test)}
          convertRomaji={question.typed_input !== 'text'}
          placeholder={placeholder}
          submitting={submitting}
        />
      )}
    </>
  );
}
