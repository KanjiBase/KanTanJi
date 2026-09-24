export { AppThemeProvider, useAppTheme, type ColorMode, type ThemeValue } from './ThemeContext';
export {
  DEFAULT_THEME,
  THEMES,
  THEME_NAMES,
  isThemeName,
  type Palette,
  type ThemeDefinition,
  type ThemeName,
} from './palettes';

import { useAppTheme } from './ThemeContext';
import type { Palette } from './palettes';

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
  xxxl: 48,
} as const;

export const radius = {
  sm: 8,
  md: 12,
  lg: 18,
  pill: 999,
} as const;

/** Widest the content column ever gets on a desktop browser. */
export const CONTENT_MAX_WIDTH = 880;

export type Theme = {
  palette: Palette;
  spacing: typeof spacing;
  radius: typeof radius;
  isDark: boolean;
};

/**
 * The palette for the current theme and light/dark mode.
 *
 * Kept as its own hook so the hundreds of call sites do not have to know the
 * appearance context exists.
 */
export function useTheme(): Theme {
  const { palette, isDark } = useAppTheme();
  return { palette, spacing, radius, isDark };
}
