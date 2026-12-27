import type { ComponentType } from 'react';

import * as imiToReading from './imi_to_reading/Question';
import * as imiToTango from './imi_to_tango/Question';
import type { GradedKey } from './registry';
import type { FeedbackProps, QuestionProps } from './shared/types';
import * as tangoToImi from './tango_to_imi/Question';
import * as tangoToReading from './tango_to_reading/Question';
import * as tangoToReadingChoice from './tango_to_reading_choice/Question';

export type ExerciseView = {
  /** The prompt and the way to answer it. */
  Question: ComponentType<QuestionProps>;
  /** What is said once it is answered. */
  Feedback: ComponentType<FeedbackProps>;
};

/** How each exercise the app grades looks, by key. */
const VIEWS: Record<GradedKey, ExerciseView> = {
  tango_to_imi: tangoToImi,
  tango_to_reading: tangoToReading,
  imi_to_tango: imiToTango,
  imi_to_reading: imiToReading,
  tango_to_reading_choice: tangoToReadingChoice,
};

export function viewOf(mode: string): ExerciseView | undefined {
  return (VIEWS as Record<string, ExerciseView>)[mode];
}
