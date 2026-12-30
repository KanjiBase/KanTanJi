import { useEffect, useState } from 'react';

import { strokesOf } from '../api/strokes';
import type { CharacterStrokes } from '../lib/strokes';

/** How a character is written; `undefined` while it is looked up, `null` when it cannot be known. */
export function useStrokes(character: string): CharacterStrokes | null | undefined {
  const [found, setFound] = useState<{ character: string; strokes: CharacterStrokes | null } | null>(null);
  useEffect(() => {
    let cancelled = false;
    strokesOf(character)
      // Offline, without a copy: it can still be drawn, only not compared.
      .catch(() => null)
      .then((strokes) => {
        if (!cancelled) setFound({ character, strokes });
      });
    return () => {
      cancelled = true;
    };
  }, [character]);
  return found?.character === character ? found.strokes : undefined;
}
