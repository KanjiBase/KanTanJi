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
