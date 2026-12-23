import type { StepKind } from './base';
import { exercise } from './exercise';
import { homework } from './homework';
import { note } from './note';
import { test } from './test';

/** The kinds of steps, in the order they are offered. How each looks is in `components.tsx`. */
export const STEP_KINDS: readonly StepKind[] = [exercise, note, homework, test];

/** `undefined` for a kind newer than this app. */
export function getKind(key: string): StepKind | undefined {
  return STEP_KINDS.find((kind) => kind.key === key);
}
