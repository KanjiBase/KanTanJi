/**
 * Checks connecting an outside game by its code (`src/components/connectCode.ts`)
 * and that the web app's service worker leaves the games under /games/ alone
 * (`workbox-config.js`). The server's side of connecting: docs/ext-api.md,
 * "Connecting a game".
 *
 *   npm run check:games        # no server needed
 */

import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

import { cs } from '../src/i18n/cs.ts';
import { en } from '../src/i18n/en.ts';
import {
  asksToSignIn,
  connectCodeInLink,
  connectProblem,
  formatCodeInput,
  initialScopes,
  isCodeGone,
  isLinkCode,
  normalizeUserCode,
  problemField,
  withCodeInQuery,
  withoutCode,
} from '../src/components/connectCode.ts';
import { SCOPE_KEYS, scopesLabel } from '../src/components/tokenScopes.ts';
import type { TranslationKey } from '../src/i18n/index.tsx';

const connectAppSource = readFileSync(new URL('../src/components/ConnectApp.tsx', import.meta.url), 'utf8');
const settingsSource = readFileSync(new URL('../src/screens/SettingsScreen.tsx', import.meta.url), 'utf8');
const textFieldSource = readFileSync(new URL('../src/components/TextField.tsx', import.meta.url), 'utf8');

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}
function same(actual: unknown, expected: unknown, label: string): void {
  const ok = actual === expected;
  check(ok, ok ? label : `${label}\n          got:      ${String(actual)}\n          expected: ${String(expected)}`);
}

console.log('the code as typed');
same(normalizeUserCode('KQ7M-X4PD'), 'KQ7M-X4PD', 'as the app shows it');
same(normalizeUserCode('kq7mx4pd'), 'KQ7M-X4PD', 'without the dash, in lower case');
same(normalizeUserCode('  Kq7m - x4Pd '), 'KQ7M-X4PD', 'with spaces around and inside');
same(normalizeUserCode('KQ7 MX4 PD'), 'KQ7M-X4PD', 'grouped some other way');
same(normalizeUserCode('KQ7M-X4P'), null, 'one character short');
same(normalizeUserCode('KQ7M-X4PDA'), null, 'one character too many');
same(normalizeUserCode(''), null, 'nothing');
same(normalizeUserCode('KQ7M.X4PD'), null, 'a character a code never has between its halves');
same(normalizeUserCode('KQ7M-X4PĎ'), null, 'a letter outside A–Z');

console.log('the field while typing');
same(formatCodeInput('kq7m'), 'KQ7M', 'the first half gets no dash yet');
same(formatCodeInput('kq7mx'), 'KQ7M-X', 'the dash comes with the second half');
same(formatCodeInput('KQ7M-'), 'KQ7M', 'deleting back over the dash works');
same(formatCodeInput('kq7m x4pd'), 'KQ7M-X4PD', 'a pasted code with a space');
same(formatCodeInput('KQ7M-X4PD-ZZ'), 'KQ7M-X4PD', 'anything past 8 characters is cut off');
same(normalizeUserCode(formatCodeInput('kq7m x4pd')), 'KQ7M-X4PD', 'what the field shows is a code the server knows');
same(formatCodeInput(' kq7m - x4pd '), 'KQ7M-X4PD', 'a paste padded with spaces');
// The field hands every paste to formatCodeInput whole: a length limit on it
// would cut ' kq7m - x4pd ' to ' kq7m - x' first.
check(!/maxLength/.test(connectAppSource), 'the code field sets no length limit of its own');

console.log('a link that opens Settings');
same(connectCodeInLink('?connect=KQ7M-X4PD', '#/settings'), 'KQ7M-X4PD', 'in the query, before the hash');
same(connectCodeInLink('', '#/settings?connect=kq7mx4pd'), 'KQ7M-X4PD', 'in the hash, as typed by hand');
same(connectCodeInLink('?utm_source=x&connect=KQ7M-X4PD', '#/settings'), 'KQ7M-X4PD', 'beside other parameters');
same(connectCodeInLink('', '#/settings'), null, 'none');
same(connectCodeInLink('?connect=', '#/settings'), null, 'an empty one');

console.log('a code that came by link (RFC 8628, 5.4)');
const all = ['practice', 'progress:read', 'spend'];
same(initialScopes(all, true).join(' '), 'practice progress:read', 'starts without spending');
same(initialScopes(all, false).join(' '), 'practice progress:read spend', 'typed by hand, it starts with all the app asked for');
same(initialScopes(['spend'], true).length, 0, 'a request for spending alone starts with nothing ticked');
check(isLinkCode('kq7m x4pd', 'KQ7M-X4PD'), 'the link\'s code, however typed, counts as from the link');
check(!isLinkCode('KQ7M-X4PE', 'KQ7M-X4PD'), 'another code typed over it does not');
check(!isLinkCode('KQ7M-X4PD', null), 'nor any code without a link');
// Looking the code up on its own would open the dialog on a link alone; the
// learner has to press Continue.
check(!/useEffect\([\s\S]{0,400}?lookUp\(/.test(connectAppSource), 'opening a link does not look the code up by itself');
same(
  en['connect.checkCode'],
  'Only connect if this exact code is on your own device\'s screen right now. If someone sent you this link, deny it.',
  'the dialog says when to connect and when to deny',
);
check(Boolean(cs['connect.checkCode']) && cs['connect.checkCode'] !== en['connect.checkCode'], 'and says it in Czech');
check(en['connect.requestApp'].includes('{app}') && en['connect.requestApp'].includes('{name}'), 'the app and device names are both shown');
check(cs['connect.requestApp'].includes('{app}') && cs['connect.requestApp'].includes('{name}'), 'in Czech too');

// react-native-web 0.21 renders no aria-checked from accessibilityState.
check(!/accessibilityState=\{\{ checked/.test(connectAppSource) && /aria-checked=\{ticked\}/.test(connectAppSource), 'a screen reader hears whether each scope is ticked');
// A bare "Smí" over the list has no subject in Czech.
same(cs['connect.mayDo'], 'Aplikace smí', 'the Czech heading over the scopes says who may');

console.log('the code survives signing in');
const moved = (search: string, hash: string) => {
  const address = withCodeInQuery({ search, hash });
  return address ? `${address.search}${address.hash}` : null;
};
same(moved('', '#/settings?connect=KQ7M-X4PD'), '?connect=KQ7M-X4PD#/settings', 'from the hash into the query');
same(moved('?utm_source=x', '#/settings?connect=KQ7M-X4PD&tab=apps'), '?utm_source=x&connect=KQ7M-X4PD#/settings?tab=apps', 'beside other parameters on both sides');
same(moved('?connect=AAAA-BBBB', '#/settings?connect=KQ7M-X4PD'), '?connect=AAAA-BBBB#/settings', 'the query\'s own code wins, as connectCodeInLink reads it');
same(moved('?connect=KQ7M-X4PD', '#/settings'), null, 'already in the query: nothing to move');
same(moved('', '#/settings'), null, 'no code at all');
{
  // Signing in replaces the hash with #/login and then #/settings, keeping the query.
  const address = withCodeInQuery({ search: '', hash: '#/settings?connect=kq7mx4pd' });
  same(address && connectCodeInLink(address.search, '#/settings'), 'KQ7M-X4PD', 'and is still read once the hash is rewritten');
}

console.log('asking a link\'s visitor to sign in');
check(!asksToSignIn('KQ7M-X4PD', { isAuthenticated: false, isRestoring: true }), 'not while the saved session is restored');
check(asksToSignIn('KQ7M-X4PD', { isAuthenticated: false, isRestoring: false }), 'signed out once it is');
check(!asksToSignIn('KQ7M-X4PD', { isAuthenticated: true, isRestoring: false }), 'not when signed in');
check(!asksToSignIn(null, { isAuthenticated: false, isRestoring: false }), 'not without a link');
check(/asksToSignIn\(linkCode, \{ isAuthenticated, isRestoring \}\)/.test(settingsSource), 'Settings asks through it');
check(
  /onCodeSpent=\{\(\) => setSpentCode\(offeredCode\)\}/.test(settingsSource) &&
    /const linkCode = offeredCode === spentCode \? null : offeredCode;/.test(settingsSource),
  "Settings forgets the link's code once ConnectApp says it is used up or gone",
);
{
  // Answered (either way) or gone: the code is spent, and Settings must not ask to sign in for it again.
  const spentCalls = connectAppSource.match(/if \(isLinkCode\((normalized|pending\.code), initialCode\)\) onCodeSpent\?\.\(\)/g) ?? [];
  check(spentCalls.length === 3, "ConnectApp reports the link's code spent when gone at lookup, after an answer and when gone in the dialog");
  const close = /const close = \(\) => \{[^}]*\}/.exec(connectAppSource)?.[0] ?? '';
  check(close !== '' && !close.includes('onCodeSpent'), 'but not when the dialog is merely closed: the link still decides what starts ticked');
}

console.log('a code that is answered or gone leaves the address');
const cleared = (search: string, hash: string) => {
  const address = withoutCode({ search, hash });
  return address ? `${address.search}${address.hash}` : null;
};
same(cleared('?connect=KQ7M-X4PD', '#/settings'), '#/settings', 'from the query');
same(cleared('', '#/settings?connect=KQ7M-X4PD'), '#/settings', 'from the hash');
same(cleared('?utm_source=x&connect=KQ7M-X4PD', '#/settings?tab=apps'), '?utm_source=x#/settings?tab=apps', 'other parameters stay');
same(cleared('?utm_source=x', '#/settings'), null, 'nothing to clear');
check(isCodeGone(connectProblem('lookup', 404)) && isCodeGone(connectProblem('lookup', 410)), 'an unknown or spent code at lookup is gone');
check(isCodeGone(connectProblem('approve', 410)) && isCodeGone(connectProblem('deny', 404)), 'and so it is in the dialog');
check(!isCodeGone(connectProblem('approve', 403)) && !isCodeGone(connectProblem('lookup', 500)), 'a wrong password or a server error is not');

console.log('what a refusal tells the learner');
same(connectProblem('lookup', 404), 'unknownCode', 'looking up an unknown code');
same(connectProblem('lookup', 410), 'expired', 'looking up an expired, denied or used code');
same(connectProblem('approve', 403), 'wrongPassword', 'approving with a wrong password');
same(connectProblem('approve', 410), 'expired', 'approving a code that ran out meanwhile');
same(connectProblem('deny', 404), 'unknownCode', 'denying a code that is gone');
same(connectProblem('lookup', 403), null, 'a 403 elsewhere keeps the server\'s sentence');
same(connectProblem('approve', 422), null, 'anything else keeps the server\'s sentence');
same(problemField(connectProblem('lookup', 404)), 'code', 'an unknown code is told at the code field');
same(problemField(connectProblem('approve', 410)), 'code', 'so is one that ran out while the dialog was open');
same(problemField(connectProblem('approve', 403)), 'password', 'a wrong password at the password field');
same(problemField(connectProblem('lookup', 500)), null, 'a server error at no field');
check(/errorText=\{codeError\}/.test(connectAppSource), 'the code field shows its error itself');
check(/errorText=\{passwordError\}/.test(connectAppSource), 'and so does the password field');
check(
  /<Text\s+accessibilityLiveRegion="polite"[^>]*>\s*\{errorText\}\s*<\/Text>/.test(textFieldSource) &&
    !/\{errorText \?\s*\(/.test(textFieldSource),
  "a field's error region is always there, empty without an error, so a screen reader hears one appear",
);
for (const problem of ['unknownCode', 'expired', 'wrongPassword'] as const) {
  const key = `connect.${problem}` as const;
  check(Boolean(en[key]) && Boolean(cs[key]) && en[key] !== cs[key], `${key} is worded in English and Czech`);
}

console.log('what a token may do, as the learner reads it');
const english = (key: TranslationKey) => en[key];
// That SCOPE_KEYS names every TokenScope is the typecheck's job (it is a Record).
for (const [scope, key] of Object.entries(SCOPE_KEYS)) {
  check(Boolean(en[key]) && Boolean(cs[key]) && en[key] !== cs[key], `${scope} is worded in English and Czech`);
}
same(scopesLabel(['progress:read'], english), en['connect.scopeProgress'], 'reading progress alone is not called practising');
same(scopesLabel(['spend'], english), en['connect.scopeSpend'], 'spending alone is named');
same(
  scopesLabel(['practice', 'progress:read', 'spend'], english),
  [en['connect.scopePractice'], en['connect.scopeProgress'], en['connect.scopeSpend']].join(' · '),
  'every scope is named, in the server\'s order',
);
same(
  scopesLabel(['spend', 'practice'], english),
  [en['connect.scopeSpend'], en['connect.scopePractice']].join(' · '),
  'whatever comes first',
);
same(scopesLabel(['practice', 'tower:build'], english), `${en['connect.scopePractice']} · tower:build`, 'a scope newer than the app by its own name');
same(scopesLabel([], english), '', 'none');

console.log('the service worker and /games/');
const workbox = createRequire(import.meta.url)('../workbox-config.js') as {
  navigateFallbackDenylist: RegExp[];
  globIgnores?: string[];
};
const fallsBack = (path: string) => !workbox.navigateFallbackDenylist.some((rule) => rule.test(path));
check(!fallsBack('/games/yashiro/'), '/games/yashiro/ is never answered with the app');
check(!fallsBack('/games/yashiro/index.html'), 'nor a file of it');
check(!fallsBack('/games'), 'nor /games itself');
check(fallsBack('/'), 'the app\'s own start still is');
check(fallsBack('/gamesroom'), 'and a path that only begins with "games"');
check(!fallsBack('/api/v1/me') && !fallsBack('/db/'), 'the API and KanjiBase stay excluded');
check((workbox.globIgnores ?? []).includes('games/**'), 'a game exported into dist/ is not precached');

if (failures > 0) {
  console.log(`\n${failures} check(s) failed.`);
  process.exit(1);
}
console.log('\nall connect and games checks passed');
