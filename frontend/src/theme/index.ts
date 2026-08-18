import { useColorScheme } from 'react-native';

export type Palette = {
  background: string;
  surface: string;
  surfaceAlt: string;
  border: string;
  text: string;
  textMuted: string;
  primary: string;
  primaryText: string;
  primarySoft: string;
  success: string;
  successSoft: string;
  danger: string;
  dangerSoft: string;
  overlay: string;
};

export const lightPalette: Palette = {
  background: '#f5f6fa',
  surface: '#ffffff',
  surfaceAlt: '#eef0f7',
  border: '#dfe3ec',
  text: '#12151c',
  textMuted: '#646b7d',
  primary: '#4f46e5',
  primaryText: '#ffffff',
  primarySoft: '#eceafd',
  success: '#15803d',
  successSoft: '#dcfce7',
  danger: '#b91c1c',
  dangerSoft: '#fee2e2',
  overlay: 'rgba(18, 21, 28, 0.06)',
};

export const darkPalette: Palette = {
  background: '#0e1016',
  surface: '#171a23',
  surfaceAlt: '#1f2430',
  border: '#2a3040',
  text: '#f2f4f8',
  textMuted: '#9aa3b6',
  primary: '#7c74ff',
  primaryText: '#0e1016',
  primarySoft: '#242243',
  success: '#4ade80',
  successSoft: '#14331f',
  danger: '#f87171',
  dangerSoft: '#3a1a1a',
  overlay: 'rgba(0, 0, 0, 0.35)',
};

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

export function useTheme(): Theme {
  const scheme = useColorScheme();
  const isDark = scheme === 'dark';
  return { palette: isDark ? darkPalette : lightPalette, spacing, radius, isDark };
}
