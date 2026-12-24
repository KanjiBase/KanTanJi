import { useCallback } from 'react';

import { useAuth } from '../context/AuthContext';
import { exercisesFor, optionsFor } from '../exercises/registry';
import type { PracticeSet } from '../lib/practiceSet';
import type { BundleChoice } from '../lib/preferences';
import { useNavigation } from '../navigation/NavigationContext';

export type SetToStart = { set: PracticeSet | 'new' | 'draw'; size?: number; items?: string[]; choice?: BundleChoice };

/** Opens a set in the exercise chosen for it: cards on their own page, the rest as a quiz. */
export function useStartSet(): (what: SetToStart) => void {
  const { navigate } = useNavigation();
  const { isAuthenticated, isGuest } = useAuth();
  return useCallback(
    ({ set, size, items, choice }) => {
      if (!isAuthenticated && !isGuest) {
        navigate('login', { redirectTo: 'decks' });
        return;
      }
      const exercises = exercisesFor(choice?.mode);
      const [exercise] = exercises;
      if (set === 'new' || set === 'draw' || exercise.selfGraded) {
        navigate('review', { set, size, items, mode: exercises.length === 1 ? exercise.key : undefined });
      } else {
        navigate('quiz', { set, size, items, mode: exercise.key, options: optionsFor(exercise, choice?.options ?? {}) });
      }
    },
    [navigate, isAuthenticated, isGuest],
  );
}
