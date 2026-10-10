import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

/**
 * Lets the check scripts import the app's modules unchanged.
 *
 * Metro resolves `./kana` to `./kana.ts`; Node's ESM resolver does not, and
 * requires an explicit extension. Rather than putting `.ts` on every import in
 * `src/` — which would be unidiomatic and would only exist to satisfy these two
 * scripts — this hook does the same extension search Metro does.
 *
 * Confined to `scripts/`: the app itself never loads it.
 */

const CANDIDATES = ['.ts', '.tsx', '/index.ts', '/index.tsx'];
const ALREADY_EXPLICIT = /\.(m?[jt]sx?|json|node)$/;

export async function resolve(specifier, context, nextResolve) {
  const relative = specifier.startsWith('./') || specifier.startsWith('../');
  if (relative && !ALREADY_EXPLICIT.test(specifier) && context.parentURL) {
    for (const suffix of CANDIDATES) {
      const candidate = new URL(specifier + suffix, context.parentURL);
      if (existsSync(fileURLToPath(candidate))) {
        return nextResolve(specifier + suffix, context);
      }
    }
  }
  return nextResolve(specifier, context);
}
