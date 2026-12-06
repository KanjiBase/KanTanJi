/**
 * The meaning of a word or kanji in the language the learner chose.
 *
 * Library decks from KanjiBase carry every language's meaning; decks from JSON
 * files (and older cached copies) only carry `imi`, the library's primary
 * language. So: the chosen language if there is one, otherwise `imi` — the
 * same fallback as `VocabItem.meaning_in` on the server, which re-grades what
 * the device asked.
 */
export function meaningOf(
  item: { imi?: string | null; meanings?: Record<string, string> | null },
  language?: string | null,
): string {
  return (language ? item.meanings?.[language] : undefined) || item.imi || '';
}
