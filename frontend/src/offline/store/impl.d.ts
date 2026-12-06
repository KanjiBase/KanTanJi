/**
 * The platform store's shape, for the type checker.
 *
 * Metro picks `impl.native.ts` on a phone and `impl.web.ts` in a browser at
 * bundle time; TypeScript does not know about platform suffixes, so this file
 * is what it resolves `./impl` to. Both implementations are still type-checked
 * on their own, and must match these signatures.
 */
import type { LocalStore } from './types';

export function openStore(name: string): Promise<LocalStore>;
export function storageEstimate(): Promise<{ usage: number; quota: number } | null>;
export function requestPersistence(): Promise<boolean | null>;
