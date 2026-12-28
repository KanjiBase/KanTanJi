import type TowerBoard from './TowerBoard';

/** The board, once Skia can draw. On a phone it always can. */
export async function loadBoard(): Promise<typeof TowerBoard> {
  return (await import('./TowerBoard')).default;
}
