/** Trims the trailing ".0" so a whole score reads "7" rather than "7.0". */
export function formatScore(score: number): string {
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}
