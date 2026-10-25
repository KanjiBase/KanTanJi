import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { NativeModules, Platform } from 'react-native';

import { cs } from './cs';
import { en, type Dictionary, type TranslationKey } from './en';

const STORAGE_KEY = '@kantanji/language';
const MEANING_KEY = '@kantanji/meaningLanguage';

export type Language = 'en' | 'cs';

/**
 * Which language the vocabulary's meanings are shown in. Independent of the
 * interface language, so a Czech speaker can run the app in English and still
 * learn with Czech meanings, or the other way round. ``auto`` follows the
 * interface.
 */
export type MeaningPreference = 'auto' | Language;

export const LANGUAGES: { code: Language; labelKey: TranslationKey }[] = [
  { code: 'en', labelKey: 'settings.language.en' },
  { code: 'cs', labelKey: 'settings.language.cs' },
];

const DICTIONARIES: Record<Language, Dictionary> = { en, cs };

export type TranslateVars = Record<string, string | number>;

export type I18nValue = {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: TranslationKey, vars?: TranslateVars) => string;
  /** The language meanings are actually shown in, after resolving ``auto``. */
  meaningLanguage: Language;
  meaningPreference: MeaningPreference;
  setMeaningPreference: (preference: MeaningPreference) => void;
};

const I18nContext = createContext<I18nValue | null>(null);

/** Best guess at the device language, used until the user picks one. */
function detectLanguage(): Language {
  try {
    const tags: string[] = [];
    if (Platform.OS === 'web' && typeof navigator !== 'undefined') {
      tags.push(...(navigator.languages ?? []), navigator.language ?? '');
    } else {
      const settings = NativeModules?.SettingsManager?.settings;
      tags.push(
        settings?.AppleLocale ?? '',
        ...(settings?.AppleLanguages ?? []),
        NativeModules?.I18nManager?.localeIdentifier ?? '',
      );
    }
    if (tags.some((tag) => tag?.toLowerCase().startsWith('cs'))) return 'cs';
  } catch {
    // Locale detection is a nicety; English is a safe default.
  }
  return 'en';
}

function format(template: string, vars?: TranslateVars): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [language, setLanguageState] = useState<Language>(detectLanguage);
  const [meaningPreference, setMeaningPreferenceState] = useState<MeaningPreference>('auto');

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [stored, meaning] = await Promise.all([
          AsyncStorage.getItem(STORAGE_KEY),
          AsyncStorage.getItem(MEANING_KEY),
        ]);
        if (cancelled) return;
        if (stored === 'en' || stored === 'cs') setLanguageState(stored);
        if (meaning === 'auto' || meaning === 'en' || meaning === 'cs') setMeaningPreferenceState(meaning);
      } catch {
        // Keep the detected language.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const setLanguage = useCallback((next: Language) => {
    setLanguageState(next);
    void AsyncStorage.setItem(STORAGE_KEY, next).catch(() => undefined);
  }, []);

  const setMeaningPreference = useCallback((next: MeaningPreference) => {
    setMeaningPreferenceState(next);
    void AsyncStorage.setItem(MEANING_KEY, next).catch(() => undefined);
  }, []);

  const value = useMemo<I18nValue>(() => {
    const dictionary = DICTIONARIES[language] ?? en;
    return {
      language,
      setLanguage,
      t: (key, vars) => format(dictionary[key] ?? en[key] ?? key, vars),
      meaningLanguage: meaningPreference === 'auto' ? language : meaningPreference,
      meaningPreference,
      setMeaningPreference,
    };
  }, [language, setLanguage, meaningPreference, setMeaningPreference]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (value) return value;
  // Usable without a provider so a component can render in isolation.
  return {
    language: 'en',
    setLanguage: () => undefined,
    t: (key, vars) => format(en[key] ?? key, vars),
    meaningLanguage: 'en',
    meaningPreference: 'auto',
    setMeaningPreference: () => undefined,
  };
}

/** Shorthand for the common case of only needing the translate function. */
export function useT(): I18nValue['t'] {
  return useI18n().t;
}

export type { TranslationKey };
