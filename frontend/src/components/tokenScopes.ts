/**
 * What each scope of an outside app's token is called, wherever the app shows
 * one: connecting an app, and the list of tokens.
 *
 * Pure, so `scripts/check-games.mts` can run it without the app.
 */

import type { TokenScope } from '../api/tokens';
import type { TranslationKey } from '../i18n';

export const SCOPE_KEYS: Record<TokenScope, TranslationKey> = {
  practice: 'connect.scopePractice',
  'progress:read': 'connect.scopeProgress',
  spend: 'connect.scopeSpend',
};

function isKnownScope(scope: string): scope is TokenScope {
  return Object.prototype.hasOwnProperty.call(SCOPE_KEYS, scope);
}

/** A scope newer than this app is named as the server names it. */
export function scopeLabel(scope: string, translate: (key: TranslationKey) => string): string {
  return isKnownScope(scope) ? translate(SCOPE_KEYS[scope]) : scope;
}

/** Everything a token may do, one scope after another, in the server's order. */
export function scopesLabel(scopes: readonly string[], translate: (key: TranslationKey) => string): string {
  return scopes.map((scope) => scopeLabel(scope, translate)).join(' · ');
}
