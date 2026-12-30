/**
 * The meaning of a word in the language the learner chose, or `''`.
 *
 * A library word has only what KanjiBase has in that language: without a
 * meaning in it, the word does not exist there and is not asked. A personal
 * deck's word falls back to its own meaning, `imi`. The same rule as
 * `VocabItem.meaning_in` on the server, which re-grades what the device asked;
 * both are checked against `data/meaning-fixtures.json`.
 */
export function meaningOf(
  item: { imi?: string | null; meanings?: Record<string, string> | null; library?: boolean },
  language?: string | null,
): string {
  if (language && item.library) return item.meanings?.[language] ?? '';
  return (language ? item.meanings?.[language] : undefined) || item.imi || '';
}
