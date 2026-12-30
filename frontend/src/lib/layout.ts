import type { ViewStyle } from 'react-native';

/** What the phone takes on each side: its bars, a cutout, the keyboard. */
export type Edges = { top: number; right: number; bottom: number; left: number };

/**
 * The bottom edge with the keyboard up. Android reports the keyboard's height
 * from the top of the navigation bar, iOS from the bottom of the screen.
 */
export function withKeyboard(edges: Edges, keyboard: number, fromNavigationBar: boolean): Edges {
  if (keyboard <= 0) return edges;
  return { ...edges, bottom: fromNavigationBar ? edges.bottom + keyboard : Math.max(edges.bottom, keyboard) };
}

const MENU_HEIGHT = 320;
const MENU_GAP = 4;

/**
 * Where a dropdown goes: under its button, or above it when the button sits
 * low, and never over what the phone takes.
 */
export function menuPlace(
  button: { y: number; height: number },
  windowHeight: number,
  taken: Edges,
): { top?: number; bottom?: number; maxHeight: number } {
  const end = windowHeight - taken.bottom;
  const under = button.y + button.height + MENU_GAP;
  const over = Math.min(button.y - MENU_GAP, end);
  const below = end - under;
  const above = over - taken.top;
  if (below < MENU_HEIGHT && above > below) {
    return { bottom: windowHeight - over, maxHeight: Math.min(MENU_HEIGHT, above) };
  }
  return { top: under, maxHeight: Math.min(MENU_HEIGHT, below) };
}

/**
 * The text of a wrapping row, whose buttons go under it when less than `basis`
 * is left. It must not shrink: React Native ignores the `flexBasis` of a row's
 * only item that both grows and shrinks, and squeezes it instead of wrapping.
 */
export function wrappingText(basis: number): ViewStyle {
  return { flexGrow: 1, flexShrink: 0, flexBasis: basis, maxWidth: '100%' };
}

/**
 * The font size of a word or kanji shown on its own, as on a flash card: as
 * large as `largest`, smaller for a long word so it fits on one line of
 * `width` points, never under half of `largest`. Japanese characters are about
 * one em wide; furigana wider than its kanji is left to spill.
 */
export function headwordSize(text: string, width: number, largest: number): number {
  const length = Math.max(1, Array.from(text).length);
  const fitting = Math.floor(width / length);
  return Math.max(Math.round(largest / 2), Math.min(largest, fitting));
}
