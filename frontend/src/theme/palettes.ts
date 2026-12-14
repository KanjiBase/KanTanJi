/**
 * Colour themes.
 *
 * Each theme carries its own light and dark palette. The greys are tinted
 * towards the accent rather than shared, so switching theme changes the whole
 * feel of the page instead of just recolouring the buttons.
 */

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
  warning: string;
  warningSoft: string;
  overlay: string;
};

export type ThemeName = 'indigo' | 'blue' | 'green' | 'sand';

export type ThemeDefinition = {
  name: ThemeName;
  /** i18n key for the human-readable name. */
  labelKey: string;
  /** Colour shown in the theme picker. */
  swatch: string;
  /**
   * The app icon's two colours in this theme. The logo in the top bar and the
   * browser tab draw the bamboo in them (`BrandMark`, `lib/brandIcon.ts`).
   * The same in light and dark, as in the picture itself: the outline carries
   * the shape on a light page, the fill on a dark one.
   */
  icon: { outline: string; fill: string };
  light: Palette;
  dark: Palette;
};

const indigo: ThemeDefinition = {
  name: 'indigo',
  labelKey: 'settings.theme.indigo',
  swatch: '#4f46e5',
  // The picture's own colours (assets/icon_kantanji.png).
  icon: { outline: '#2c297e', fill: '#7c74ff' },
  light: {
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
    warning: '#b45309',
    warningSoft: '#fef3c7',
    overlay: 'rgba(18, 21, 28, 0.06)',
  },
  dark: {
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
    warning: '#fbbf24',
    warningSoft: '#3a2c10',
    overlay: 'rgba(0, 0, 0, 0.35)',
  },
};

const blue: ThemeDefinition = {
  name: 'blue',
  labelKey: 'settings.theme.blue',
  swatch: '#0284c7',
  icon: { outline: '#0c4a6e', fill: '#38bdf8' },
  light: {
    background: '#f2f7fb',
    surface: '#ffffff',
    surfaceAlt: '#e6f0f8',
    border: '#d3e2ee',
    text: '#0c1a25',
    textMuted: '#5a7183',
    primary: '#0284c7',
    primaryText: '#ffffff',
    primarySoft: '#dceffb',
    success: '#0f766e',
    successSoft: '#ccfbf1',
    danger: '#b91c1c',
    dangerSoft: '#fee2e2',
    warning: '#b45309',
    warningSoft: '#fef3c7',
    overlay: 'rgba(12, 26, 37, 0.06)',
  },
  dark: {
    background: '#08131c',
    surface: '#102232',
    surfaceAlt: '#162c3f',
    border: '#22415a',
    text: '#eef6fb',
    textMuted: '#8fa9bd',
    primary: '#38bdf8',
    primaryText: '#08131c',
    primarySoft: '#123448',
    success: '#2dd4bf',
    successSoft: '#0d3330',
    danger: '#f87171',
    dangerSoft: '#3a1a1a',
    warning: '#fbbf24',
    warningSoft: '#3a2c10',
    overlay: 'rgba(0, 0, 0, 0.4)',
  },
};

const green: ThemeDefinition = {
  name: 'green',
  labelKey: 'settings.theme.green',
  swatch: '#059669',
  icon: { outline: '#064e3b', fill: '#34d399' },
  light: {
    background: '#f2f9f5',
    surface: '#ffffff',
    surfaceAlt: '#e5f3ea',
    border: '#d1e7db',
    text: '#0d1c15',
    textMuted: '#5a7567',
    primary: '#059669',
    primaryText: '#ffffff',
    primarySoft: '#d6f5e6',
    success: '#15803d',
    successSoft: '#dcfce7',
    danger: '#b91c1c',
    dangerSoft: '#fee2e2',
    warning: '#b45309',
    warningSoft: '#fef3c7',
    overlay: 'rgba(13, 28, 21, 0.06)',
  },
  dark: {
    background: '#08150f',
    surface: '#11241a',
    surfaceAlt: '#182f22',
    border: '#254535',
    text: '#eefaf3',
    textMuted: '#8eae9c',
    primary: '#34d399',
    primaryText: '#08150f',
    primarySoft: '#123528',
    success: '#4ade80',
    successSoft: '#14331f',
    danger: '#f87171',
    dangerSoft: '#3a1a1a',
    warning: '#fbbf24',
    warningSoft: '#3a2c10',
    overlay: 'rgba(0, 0, 0, 0.4)',
  },
};

const sand: ThemeDefinition = {
  name: 'sand',
  labelKey: 'settings.theme.sand',
  swatch: '#b45309',
  icon: { outline: '#78350f', fill: '#e8a54e' },
  light: {
    background: '#faf6f0',
    surface: '#fffdfa',
    surfaceAlt: '#f1e9dd',
    border: '#e3d7c6',
    text: '#231a10',
    textMuted: '#7a6a56',
    primary: '#b45309',
    primaryText: '#ffffff',
    primarySoft: '#f7e6d2',
    success: '#4d7c0f',
    successSoft: '#e6f2d5',
    danger: '#b91c1c',
    dangerSoft: '#fbe3e0',
    warning: '#a16207',
    warningSoft: '#fdf0d5',
    overlay: 'rgba(35, 26, 16, 0.06)',
  },
  dark: {
    background: '#161009',
    surface: '#231a11',
    surfaceAlt: '#2e2317',
    border: '#453522',
    text: '#f8f1e7',
    textMuted: '#b3a08a',
    primary: '#e8a54e',
    primaryText: '#161009',
    primarySoft: '#3a2916',
    success: '#a3d158',
    successSoft: '#26320f',
    danger: '#f19a91',
    dangerSoft: '#3a1c19',
    warning: '#fbbf24',
    warningSoft: '#3a2c10',
    overlay: 'rgba(0, 0, 0, 0.45)',
  },
};

export const THEMES: Record<ThemeName, ThemeDefinition> = { indigo, blue, green, sand };

export const THEME_NAMES = Object.keys(THEMES) as ThemeName[];

export const DEFAULT_THEME: ThemeName = 'indigo';

export function isThemeName(value: string): value is ThemeName {
  return Object.prototype.hasOwnProperty.call(THEMES, value);
}
