import { useEffect, useState } from 'react';

import { useSync } from '../context/SyncContext';
import { LANGUAGES } from '../i18n';
import { courseLanguages } from '../lib/languages';
import { cachedDeckList } from '../offline/cache';

const WITHOUT_COURSES: string[] = LANGUAGES.map((item) => item.code);

/**
 * The languages meanings can be shown in: those of the courses. Read from the
 * deck list on the device, which every sync refreshes, so it works offline.
 * Without a course there is nothing to go by, and the app's own are offered.
 */
export function useMeaningLanguages(): string[] {
  const { version } = useSync();
  const [languages, setLanguages] = useState(WITHOUT_COURSES);

  useEffect(() => {
    let cancelled = false;
    void cachedDeckList().then((decks) => {
      const found = courseLanguages(decks ?? []);
      if (!cancelled) setLanguages(found.length > 0 ? found : WITHOUT_COURSES);
    });
    return () => {
      cancelled = true;
    };
  }, [version]);

  return languages;
}
