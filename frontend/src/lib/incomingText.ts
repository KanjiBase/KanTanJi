import { MAX_TEXT } from './words';

/**
 * A text on its way in from another app: selected on Android, shared on iOS.
 *
 * It is held here until the page for adding a word takes it, because the way
 * there may lead through signing in. Any app can send one, so it only ever
 * fills the form in.
 */

const LINK = /^kantanji:\/\/addword\/?\?(?:[^#]*&)?text=([^&#]*)/i;

/** The text a `kantanji://addWord?text=…` link carries, or `null` for any other link. */
export function textOfLink(link: string | null | undefined): string | null {
  const encoded = link ? LINK.exec(link)?.[1] : undefined;
  if (!encoded) return null;
  try {
    return decodeURIComponent(encoded).trim().slice(0, MAX_TEXT) || null;
  } catch {
    // Not percent-encoded UTF-8, so not a link this app made.
    return null;
  }
}

let held: string | null = null;
let taker: ((text: string) => void) | null = null;

export function offerText(text: string): void {
  if (taker) taker(text);
  else held = text;
}

/** Take what is held and whatever comes while on screen. Returns the way to stop. */
export function takeTexts(take: (text: string) => void): () => void {
  taker = take;
  if (held !== null) {
    const text = held;
    held = null;
    take(text);
  }
  return () => {
    if (taker === take) taker = null;
  };
}
