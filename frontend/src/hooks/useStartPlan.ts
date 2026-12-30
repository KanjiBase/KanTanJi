import { useCallback } from 'react';

import { useAuth } from '../context/AuthContext';
import { exercisesOf } from '../lib/practicePlan';
import type { PracticeSetup } from '../lib/preferences';
import { useNavigation } from '../navigation/NavigationContext';

/** Starts a practice put together by hand: only cards on the page for cards, anything else as a quiz. */
export function useStartPlan(): (plan: PracticeSetup) => void {
  const { navigate } = useNavigation();
  const { isAuthenticated, isGuest } = useAuth();
  return useCallback(
    (plan) => {
      // Guests may practise; only saving progress needs an account.
      if (!isAuthenticated && !isGuest) navigate('login', { redirectTo: 'decks' });
      else if (exercisesOf(plan).every((exercise) => exercise.selfGraded)) navigate('review', { set: 'plan', plan });
      else navigate('quiz', { plan });
    },
    [navigate, isAuthenticated, isGuest],
  );
}
