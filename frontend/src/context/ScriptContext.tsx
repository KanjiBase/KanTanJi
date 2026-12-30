import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { useDeal } from '../hooks/useDeal';
import { usePreference } from '../hooks/usePreference';
import type { FuriganaChoice } from '../lib/preferences';
import { DEFAULT_SCRIPT, knownKanji, written, writtenWord, type Script } from '../lib/script';
import type { RubySegment } from '../types';
import { useSync } from './SyncContext';

type ScriptValue = {
  script: Script;
  setScript: (script: Script) => void;
  /** Whether furigana waits for a tap (`FuriganaArea`) or is always shown. */
  furigana: FuriganaChoice;
  setFurigana: (furigana: FuriganaChoice) => void;
  /** A word's parts as the script writes it. */
  write: (segments: RubySegment[]) => RubySegment[];
  /** A word as plain text, from its surface and reading. */
  writeWord: (surface: string, reading?: string | null) => string;
};

const NONE: ReadonlySet<string> = new Set();
const ScriptContext = createContext<ScriptValue | null>(null);

/**
 * How Japanese is written everywhere in the app (`lib/script.ts`), chosen in
 * Settings and the same on every device. For "the kanji I know", what is known
 * is read from the device whenever practice or the decks change.
 */
export function ScriptProvider({ children }: { children: React.ReactNode }) {
  const [chosen, save] = usePreference('script', { live: true });
  const script = chosen?.script ?? DEFAULT_SCRIPT;
  const furigana = chosen?.furigana ?? 'tap';
  const read = useDeal();
  const { version } = useSync();
  const [order] = usePreference('order', { live: true });
  const [active] = usePreference('activeDecks', { live: true });
  const decided = JSON.stringify([order, active]);
  //-- Until it is read, everything stays in kanji: better than a flash of kana.
  const [known, setKnown] = useState<ReadonlySet<string> | null>(null);

  useEffect(() => {
    if (script !== 'learnt' || !read) return;
    let cancelled = false;
    void read(0).then((deal) => {
      if (!cancelled) setKnown(knownKanji(deal.sources, deal.schedule));
    });
    return () => {
      cancelled = true;
    };
  }, [script, read, version, decided]);

  const shown: Script = script === 'learnt' && known === null ? 'kanji' : script;
  const set = useMemo(() => known ?? NONE, [known]);
  const setScript = useCallback((next: Script) => save({ script: next, furigana }), [save, furigana]);
  const setFurigana = useCallback((next: FuriganaChoice) => save({ script, furigana: next }), [save, script]);
  const value = useMemo<ScriptValue>(
    () => ({
      script,
      setScript,
      furigana,
      setFurigana,
      write: (segments) => written(segments, shown, set),
      writeWord: (surface, reading) => writtenWord(surface, reading, shown, set),
    }),
    [script, setScript, furigana, setFurigana, shown, set],
  );
  return <ScriptContext.Provider value={value}>{children}</ScriptContext.Provider>;
}

/** Outside the provider (a check, a test page), everything is in kanji. */
const AS_WRITTEN: ScriptValue = {
  script: DEFAULT_SCRIPT,
  setScript: () => undefined,
  furigana: 'always',
  setFurigana: () => undefined,
  write: (segments) => segments,
  writeWord: (surface) => surface,
};

export function useScript(): ScriptValue {
  return useContext(ScriptContext) ?? AS_WRITTEN;
}
