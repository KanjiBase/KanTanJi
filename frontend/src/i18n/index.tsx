import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { NativeModules, Platform } from 'react-native';

import { cs } from './cs';
import { en, type Dictionary, type TranslationKey } from './en';

const STORAGE_KEY = '@kantanji/language';

export type Language = 'en' | 'cs';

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

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const stored = await AsyncStorage.getItem(STORAGE_KEY);
        if (!cancelled && (stored === 'en' || stored === 'cs')) setLanguageState(stored);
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

  const value = useMemo<I18nValue>(() => {
    const dictionary = DICTIONARIES[language] ?? en;
    return {
      language,
      setLanguage,
      t: (key, vars) => format(dictionary[key] ?? en[key] ?? key, vars),
    };
  }, [language, setLanguage]);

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
  };
}

/** Shorthand for the common case of only needing the translate function. */
export function useT(): I18nValue['t'] {
  return useI18n().t;
}

export type { TranslationKey };
