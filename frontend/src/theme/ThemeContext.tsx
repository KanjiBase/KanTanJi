import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { Platform, useColorScheme } from 'react-native';

import { useThemeFavicon } from '../lib/brandIcon';
import {
  DEFAULT_THEME,
  THEMES,
  type Palette,
  type ThemeName,
  isThemeName,
} from './palettes';

const STORAGE_KEY = '@kantanji/appearance';

/** `system` follows the device; the other two override it. */
export type ColorMode = 'system' | 'light' | 'dark';

export type ThemeValue = {
  palette: Palette;
  isDark: boolean;
  /** What the user chose, which may be `system`. */
  mode: ColorMode;
  /** What that resolves to right now. */
  resolvedMode: 'light' | 'dark';
  themeName: ThemeName;
  setMode: (mode: ColorMode) => void;
  setThemeName: (name: ThemeName) => void;
  toggleDark: () => void;
};

const ThemeContext = createContext<ThemeValue | null>(null);

type Stored = { mode?: ColorMode; theme?: string };

export function AppThemeProvider({ children }: { children: React.ReactNode }) {
  const systemScheme = useColorScheme();
  const [mode, setModeState] = useState<ColorMode>('system');
  const [themeName, setThemeNameState] = useState<ThemeName>(DEFAULT_THEME);

  // Restore the saved appearance; a missing or unreadable store just leaves
  // the defaults in place.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const raw = await AsyncStorage.getItem(STORAGE_KEY);
        if (!raw || cancelled) return;
        const stored = JSON.parse(raw) as Stored;
        if (stored.mode === 'light' || stored.mode === 'dark' || stored.mode === 'system') {
          setModeState(stored.mode);
        }
        if (stored.theme && isThemeName(stored.theme)) setThemeNameState(stored.theme);
      } catch {
        // Appearance is a preference, never worth failing a render over.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const setMode = useCallback(
    (next: ColorMode) => {
      setModeState(next);
      void AsyncStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ mode: next, theme: themeName }),
      ).catch(() => undefined);
    },
    [themeName],
  );

  const setThemeName = useCallback(
    (next: ThemeName) => {
      setThemeNameState(next);
      void AsyncStorage.setItem(STORAGE_KEY, JSON.stringify({ mode, theme: next })).catch(
        () => undefined,
      );
    },
    [mode],
  );

  const resolvedMode: 'light' | 'dark' =
    mode === 'system' ? (systemScheme === 'dark' ? 'dark' : 'light') : mode;

  const toggleDark = useCallback(
    () => setMode(resolvedMode === 'dark' ? 'light' : 'dark'),
    [resolvedMode, setMode],
  );

  const value = useMemo<ThemeValue>(() => {
    const definition = THEMES[themeName] ?? THEMES[DEFAULT_THEME];
    const isDark = resolvedMode === 'dark';
    return {
      palette: isDark ? definition.dark : definition.light,
      isDark,
      mode,
      resolvedMode,
      themeName,
      setMode,
      setThemeName,
      toggleDark,
    };
  }, [themeName, resolvedMode, mode, setMode, setThemeName, toggleDark]);

  useWebChrome(value.palette, value.isDark);
  // The browser tab's bamboo in the theme's colours (web only).
  useThemeFavicon((THEMES[themeName] ?? THEMES[DEFAULT_THEME]).icon);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

/**
 * The browser's own chrome in the theme's colours: scrollbars, and
 * `color-scheme` so form controls and the page's own scrollbar follow light or
 * dark. Rewritten whenever the theme or the mode changes. Web only; a phone's
 * scroll indicators are the system's.
 *
 * Chromium and Safari take the `::-webkit-scrollbar` rules: a slim, rounded
 * thumb with no arrow buttons. Firefox has no such selector, so it gets
 * `scrollbar-color` instead — kept out of Chromium on purpose, where (since
 * version 121) setting it would switch the webkit rules off.
 */
function useWebChrome(palette: Palette, isDark: boolean): void {
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const id = 'kantanji-scrollbars';
    let style = document.getElementById(id) as HTMLStyleElement | null;
    if (!style) {
      style = document.createElement('style');
      style.id = id;
      document.head.appendChild(style);
    }
    const thumb = palette.border;
    const hover = palette.textMuted;
    style.textContent = `
:root { color-scheme: ${isDark ? 'dark' : 'light'}; }
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track, ::-webkit-scrollbar-corner { background: transparent; }
::-webkit-scrollbar-thumb {
  background-color: ${thumb};
  border-radius: 999px;
  border: 2px solid transparent;
  background-clip: padding-box;
}
::-webkit-scrollbar-thumb:hover { background-color: ${hover}; }
::-webkit-scrollbar-button { display: none; width: 0; height: 0; }
@supports not selector(::-webkit-scrollbar) {
  * { scrollbar-width: thin; scrollbar-color: ${thumb} transparent; }
}
`;
  }, [palette, isDark]);
}

/**
 * Falls back to the default light palette when used outside the provider, so a
 * component can still render (in a test, say) without one.
 */
export function useAppTheme(): ThemeValue {
  const value = useContext(ThemeContext);
  if (value) return value;
  return {
    palette: THEMES[DEFAULT_THEME].light,
    isDark: false,
    mode: 'system',
    resolvedMode: 'light',
    themeName: DEFAULT_THEME,
    setMode: () => undefined,
    setThemeName: () => undefined,
    toggleDark: () => undefined,
  };
}
