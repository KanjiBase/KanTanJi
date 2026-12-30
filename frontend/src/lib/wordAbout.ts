import type { AboutWord, RubySegment, VocabItem } from '../types';

/**
 * What KanjiBase says about a word in one language, to show once it has been
 * answered: its notes, the most important first, and its example sentences.
 * Strict like a meaning: a note or a translation the language does not have is
 * left out, not borrowed, and an example without its translation with it.
 * `null` when there is nothing to show.
 */
export function aboutWord(item: Pick<VocabItem, 'notes' | 'examples'>, language: string | null): AboutWord | null {
  if (!language) return null;
  const notes = [...(item.notes?.[language] ?? [])]
    .sort((a, b) => (a.significance ?? 0) - (b.significance ?? 0))
    .map((note) => ({ label: note.label, text: note.text.trim() }))
    .filter((note) => note.text);
  const examples: { segments: RubySegment[]; translation: string }[] = [];
  for (const example of item.examples ?? []) {
    const translation = example.translations[language];
    if (translation) examples.push({ segments: example.segments, translation });
  }
  return notes.length > 0 || examples.length > 0 ? { notes, examples } : null;
}
