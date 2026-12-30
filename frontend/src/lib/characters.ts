/**
 * Choosing kanji by their place in the order a deck teaches them in.
 */

const RANGE = /^(.+?)\s*[-–—~〜]\s*(.+)$/u;

/** The kanji meant by one end of a range: itself, or its number in the order. */
export function characterAt(typed: string, order: string[]): string | null {
  const text = typed.trim();
  if (/^\d+$/.test(text)) return order[Number(text) - 1] ?? null;
  return order.includes(text) ? text : null;
}

/** The kanji from one to another, both included; whatever is left out is the end of the order. */
export function between(order: string[], first: string | null, last: string | null): string[] {
  const start = first === null ? 0 : order.indexOf(first);
  const end = last === null ? order.length - 1 : order.indexOf(last);
  return start < 0 || end < start ? [] : order.slice(start, end + 1);
}

/**
 * What was typed to choose kanji: `1-20`, `一-十`, `5`, or just the kanji
 * themselves, several of these with commas or spaces. `unknown` is what of it
 * the order does not have.
 */
export function parseCharacters(typed: string, order: string[]): { characters: string[]; unknown: string[] } {
  const chosen = new Set<string>();
  const unknown: string[] = [];
  // Spaces around a dash belong to the range.
  const parts = typed.replace(/\s*([-–—~〜])\s*/gu, '$1').split(/[\s,、;，]+/u).filter(Boolean);
  for (const part of parts) {
    const range = RANGE.exec(part);
    if (range) {
      const [first, last] = [characterAt(range[1], order), characterAt(range[2], order)];
      const found = first && last ? between(order, first, last) : [];
      if (found.length === 0) unknown.push(part);
      found.forEach((one) => chosen.add(one));
      continue;
    }
    if (/^\d+$/.test(part)) {
      const one = characterAt(part, order);
      if (one) chosen.add(one);
      else unknown.push(part);
      continue;
    }
    for (const one of Array.from(part)) {
      if (order.includes(one)) chosen.add(one);
      else unknown.push(one);
    }
  }
  return { characters: inOrder([...chosen], order), unknown };
}

/** As the order has them; those it does not have come last. */
export function inOrder(characters: string[], order: string[]): string[] {
  const place = new Map(order.map((one, index) => [one, index]));
  return [...characters].sort((a, b) => (place.get(a) ?? Infinity) - (place.get(b) ?? Infinity) || 0);
}

/** A few kanji as one short line: `山川空`, `山 – 川 (12)` when they follow each other, else `山川空火水 +7`. */
export function spanOf(characters: string[], order: string[] = []): string {
  if (characters.length <= 5) return characters.join('');
  const sorted = inOrder(characters, order);
  const start = order.indexOf(sorted[0]);
  const together = start >= 0 && sorted.every((one, index) => order[start + index] === one);
  return together
    ? `${sorted[0]} – ${sorted[sorted.length - 1]} (${sorted.length})`
    : `${sorted.slice(0, 5).join('')} +${sorted.length - 5}`;
}
