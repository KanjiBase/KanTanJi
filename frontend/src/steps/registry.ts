import type { StepKind } from './base';
import { exercise } from './exercise';
import { file } from './file';
import { homework } from './homework';
import { note } from './note';
import { reading } from './reading';
import { test } from './test';

/** The kinds of steps, in the order they are offered. How each is written is in `editors.tsx`, what a student gets in `views.tsx`. */
export const STEP_KINDS: readonly StepKind[] = [exercise, reading, file, note, homework, test];

/** `undefined` for a kind newer than this app. */
export function getKind(key: string): StepKind | undefined {
  return STEP_KINDS.find((kind) => kind.key === key);
}
