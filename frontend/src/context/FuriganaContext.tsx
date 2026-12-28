import React, { createContext, useContext, useMemo, useState } from 'react';

import Screen from '../components/Screen';
import { useScript } from './ScriptContext';

type Area = {
  /** Whether furigana in the area is shown now. */
  shown: boolean;
  /** Whether it waits for a tap (Settings); false: always shown. */
  waits: boolean;
  /** Shows or hides it. */
  toggle: () => void;
};

const AreaContext = createContext<Area | null>(null);

/**
 * A screen whose furigana waits for a tap, as an Anki card shows it, so the
 * learner reads before leaning on it. With furigana always shown (Settings),
 * it is always shown. A new `resetOn` (a card turned over) hides it again.
 */
export function FuriganaArea({ resetOn, children }: { resetOn: unknown; children: React.ReactNode }) {
  const { furigana } = useScript();
  const waits = furigana === 'tap';
  // Kept with what it was tapped for, so a new card starts hidden on its very first frame.
  const [tappedFor, setTappedFor] = useState<{ on: unknown } | null>(null);
  const tapped = tappedFor !== null && tappedFor.on === resetOn;
  const value = useMemo<Area>(
    () => ({ shown: !waits || tapped, waits, toggle: () => setTappedFor(tapped ? null : { on: resetOn }) }),
    [waits, tapped, resetOn],
  );
  return <AreaContext.Provider value={value}>{children}</AreaContext.Provider>;
}

/**
 * The page of a `FuriganaArea`: a tap anywhere on it that is not a button's,
 * a link's or a drawing pad's shows or hides the furigana.
 */
export function FuriganaScreen(props: Omit<React.ComponentProps<typeof Screen>, 'onTapAnywhere'>) {
  const area = useFuriganaShown();
  return <Screen {...props} onTapAnywhere={area.waits ? area.toggle : undefined} />;
}

const ALWAYS: Area = { shown: true, waits: false, toggle: () => undefined };

/** Whether furigana is shown here: outside an area, always. */
export function useFuriganaShown(): Area {
  return useContext(AreaContext) ?? ALWAYS;
}
