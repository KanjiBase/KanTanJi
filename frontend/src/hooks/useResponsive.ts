import { useWindowDimensions } from 'react-native';

export type Breakpoint = 'compact' | 'medium' | 'expanded';

/**
 * Single source of truth for layout decisions, so screens never branch on
 * `Platform.OS` when what they really mean is "is there room for two columns".
 */
export function useResponsive() {
  const { width, height } = useWindowDimensions();

  const breakpoint: Breakpoint = width < 600 ? 'compact' : width < 960 ? 'medium' : 'expanded';

  return {
    width,
    height,
    breakpoint,
    isCompact: breakpoint === 'compact',
    isWide: breakpoint !== 'compact',
    /** Two-column answer grid only pays off once the viewport is reasonably wide. */
    optionColumns: width >= 720 ? 2 : 1,
  };
}
