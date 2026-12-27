import React, { createContext, useContext, useMemo, useState } from 'react';
import { Pressable, StyleSheet } from 'react-native';

import { spacing } from '../theme';
import { useScript } from './ScriptContext';

type Area = {
  /** Whether furigana in the area is shown now. */
  shown: boolean;
  /** Whether it waits for a tap (Settings); false: always shown. */
  waits: boolean;
  /** Shows or hides it, for a control a screen reader can reach. */
  toggle: () => void;
};

const AreaContext = createContext<Area | null>(null);

/**
 * A part of the screen whose furigana waits for a tap anywhere on it, as an
 * Anki card shows it, so the learner reads before leaning on it. A tap on a
 * button, a link or a drawing pad is theirs; any other tap shows or hides the
 * furigana. With furigana always shown (Settings), it does nothing.
 * Give it a `key` to hide the furigana again, such as when a card turns.
 */
export function FuriganaArea({ children }: { children: React.ReactNode }) {
  const { furigana } = useScript();
  const waits = furigana === 'tap';
  const [tapped, setTapped] = useState(false);
  const value = useMemo<Area>(
    () => ({ shown: !waits || tapped, waits, toggle: () => setTapped((now) => !now) }),
    [waits, tapped],
  );
  return (
    <AreaContext.Provider value={value}>
      <Pressable
        style={styles.area}
        disabled={!waits}
        onPress={value.toggle}
        // The furigana is also read out by a screen reader, so the area itself is no control.
        accessible={false}
      >
        {children}
      </Pressable>
    </AreaContext.Provider>
  );
}

const ALWAYS: Area = { shown: true, waits: false, toggle: () => undefined };

/** Whether furigana is shown here: outside an area, always. */
export function useFuriganaShown(): Area {
  return useContext(AreaContext) ?? ALWAYS;
}

const styles = StyleSheet.create({
  area: { alignSelf: 'stretch', gap: spacing.lg },
});
