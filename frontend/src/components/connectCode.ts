/**
 * The code an outside app shows while it waits to be connected (docs/ext-api.md,
 * "Connecting a game"): 8 letters and digits, written `KQ7M-X4PD`.
 *
 * Pure, so `scripts/check-games.mts` can run it without the app.
 */

const CODE_LENGTH = 8;
const HALF = CODE_LENGTH / 2;

function codeCharacters(text: string): string {
  return text.toUpperCase().replace(/[^A-Z0-9]/g, '');
}

/**
 * The field's text while the learner types or pastes: upper case, the dash put
 * in once the second half starts, anything longer cut off. Only the dash is
 * added, so deleting back over it works as expected. This is the field's only
 * length limit: one on the field itself cuts a padded paste before it gets here.
 */
export function formatCodeInput(text: string): string {
  const chars = codeCharacters(text).slice(0, CODE_LENGTH);
  return chars.length > HALF ? `${chars.slice(0, HALF)}-${chars.slice(HALF)}` : chars;
}

/**
 * The code as the server names it (`KQ7M-X4PD`), or null when the text cannot
 * be one. Which letters the server deals is its own business; an unknown code
 * gets its 404 there.
 */
export function normalizeUserCode(text: string): string | null {
  const chars = codeCharacters(text);
  if (chars.length !== CODE_LENGTH || /[^A-Z0-9\s-]/i.test(text)) return null;
  return `${chars.slice(0, HALF)}-${chars.slice(HALF)}`;
}

/**
 * A code in a link that opens Settings (`/?connect=KQ7M-X4PD#/settings`, or
 * `#/settings?connect=…`), as the field shows it; null without one.
 */
export function connectCodeInLink(search: string, hash: string): string | null {
  const inHash = hash.includes('?') ? hash.slice(hash.indexOf('?')) : '';
  const raw = new URLSearchParams(search).get('connect') ?? new URLSearchParams(inHash).get('connect');
  return raw ? formatCodeInput(raw) : null;
}

/** The parts of the page's address a link's code can sit in. */
export type Address = { search: string; hash: string };

/**
 * The address with a code from the hash (`#/settings?connect=…`) moved into
 * the query, or null when the hash holds none. Signing in rewrites the hash;
 * the query outlives it.
 */
export function withCodeInQuery({ search, hash }: Address): Address | null {
  const at = hash.indexOf('?');
  if (at < 0) return null;
  const inHash = new URLSearchParams(hash.slice(at));
  const raw = inHash.get('connect');
  if (raw === null) return null;
  inHash.delete('connect');
  const query = new URLSearchParams(search);
  if (!query.has('connect')) query.set('connect', raw);
  return { search: joinQuery(query), hash: hash.slice(0, at) + joinQuery(inHash) };
}

/** The address with no code left in it, or null when it holds none. */
export function withoutCode({ search, hash }: Address): Address | null {
  const at = hash.indexOf('?');
  const query = new URLSearchParams(search);
  const inHash = new URLSearchParams(at < 0 ? '' : hash.slice(at));
  if (!query.has('connect') && !inHash.has('connect')) return null;
  query.delete('connect');
  inHash.delete('connect');
  return { search: joinQuery(query), hash: (at < 0 ? hash : hash.slice(0, at)) + joinQuery(inHash) };
}

function joinQuery(params: URLSearchParams): string {
  const text = params.toString();
  return text ? `?${text}` : '';
}

/**
 * What starts ticked when the learner sees a request. A link can be sent by
 * anyone, not only shown by the learner's own device (RFC 8628, 5.4), so a
 * request reached by one never starts out allowed to spend bamboo.
 */
export function initialScopes<S extends string>(requested: readonly S[], fromLink: boolean): S[] {
  return fromLink ? requested.filter((scope) => scope !== 'spend') : [...requested];
}

/** Whether the code looked up is the one a link brought, however either was typed. */
export function isLinkCode(code: string, linkCode: string | null | undefined): boolean {
  if (!linkCode) return false;
  const fromLink = normalizeUserCode(linkCode);
  return fromLink !== null && fromLink === normalizeUserCode(code);
}

/**
 * Whether Settings asks a link's visitor to sign in first. Only once the
 * saved session is restored (the flags Navigator settles on): before that a
 * signed-in learner merely looks signed out.
 */
export function asksToSignIn(
  linkCode: string | null | undefined,
  auth: { isAuthenticated: boolean; isRestoring: boolean },
): boolean {
  return Boolean(linkCode) && !auth.isRestoring && !auth.isAuthenticated;
}

/** Which step of connecting failed: looking the code up, or saying yes or no to it. */
export type ConnectStep = 'lookup' | 'approve' | 'deny';

export type ConnectProblem = 'unknownCode' | 'expired' | 'wrongPassword';

/**
 * What a refusal means for the learner. The server's own sentence is English
 * and speaks of the API; these are worded for the person at the screen. Any
 * other status keeps the server's sentence (null here).
 */
export function connectProblem(step: ConnectStep, status: number): ConnectProblem | null {
  if (status === 404) return 'unknownCode';
  if (status === 410) return 'expired';
  // Approving checks the password as `POST /tokens` does: a wrong one is 403.
  if (step === 'approve' && status === 403) return 'wrongPassword';
  return null;
}

/**
 * The field a refusal is about, so it is told there (and read out with the
 * field); null for one that belongs to no field.
 */
export function problemField(problem: ConnectProblem | null): 'code' | 'password' | null {
  if (problem === 'unknownCode' || problem === 'expired') return 'code';
  if (problem === 'wrongPassword') return 'password';
  return null;
}

/** Whether a refusal means no one can ever answer the code again. */
export function isCodeGone(problem: ConnectProblem | null): boolean {
  return problem === 'unknownCode' || problem === 'expired';
}
