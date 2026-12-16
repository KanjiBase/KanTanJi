// One entry's text in one language, as the Translations page edits it.
// The server matches example translations to sentences and lesson names to
// lesson keys; here every text is laid out along the entry's own parts, so an
// edit always fits the entry as it is now (left-over texts drop out).
import type { ContentType, EntryText, TranslationDoc } from "../api/types";

interface BaseExample {
  text: string;
}
interface BaseLesson {
  key: string;
}

export function emptyTranslation(entry: Pick<EntryText, "id" | "type">, lang: string): TranslationDoc {
  return {
    target_type: entry.type,
    target_id: entry.id,
    lang,
    meaning: "",
    notes: [],
    examples: [],
    description: "",
    name: "",
    lessons: [],
    title: "",
    attribution: "",
  };
}

/** Hands out texts by what they belong to, each once and in order (duplicate sentences keep their own). */
function matcher(pairs: { owner: string; value: string }[]): (owner: string) => string {
  const left = new Map<string, string[]>();
  for (const { owner, value } of pairs) left.set(owner, [...(left.get(owner) ?? []), value]);
  return (owner) => left.get(owner)?.shift() ?? "";
}

const baseExamples = (entry: EntryText) => (entry.entry.examples as BaseExample[] | undefined) ?? [];
const baseLessons = (entry: EntryText) => (entry.entry.lessons as BaseLesson[] | undefined) ?? [];
const noteCount = (entry: EntryText) => ((entry.entry.notes as unknown[] | undefined) ?? []).length;

/** Example translations along the entry's sentences ("" where there is none). */
export function exampleTexts(entry: EntryText, doc: TranslationDoc | null): string[] {
  const take = matcher((doc?.examples ?? []).map((e) => ({ owner: e.text, value: e.translation })));
  return baseExamples(entry).map((e) => take(e.text));
}

/** Lesson names along the entry's lessons. */
export function lessonNames(entry: EntryText, doc: TranslationDoc | null): string[] {
  const take = matcher((doc?.lessons ?? []).map((l) => ({ owner: l.key, value: l.name })));
  return baseLessons(entry).map((l) => take(l.key));
}

/** The document laid out along the entry: what the server would store for it. */
export function normalise(entry: EntryText, doc: TranslationDoc | null, lang: string): TranslationDoc {
  const out = emptyTranslation(entry, lang);
  if (!doc) return out;
  const type: ContentType = entry.type;
  if (type === "kanji" || type === "vocab") {
    out.meaning = doc.meaning.trim();
    const notes = Array.from({ length: noteCount(entry) }, (_, i) => ({
      label: doc.notes[i]?.label.trim() ?? "",
      text: doc.notes[i]?.text.trim() ?? "",
    }));
    while (notes.length && !notes[notes.length - 1].label && !notes[notes.length - 1].text) notes.pop();
    out.notes = notes;
  }
  if (type === "vocab") {
    const texts = exampleTexts(entry, doc);
    out.examples = baseExamples(entry)
      .map((e, i) => ({ text: e.text, translation: texts[i].trim() }))
      .filter((e) => e.translation);
  }
  if (type === "collection") {
    out.name = doc.name.trim();
    out.description = doc.description.trim();
    const names = lessonNames(entry, doc);
    out.lessons = baseLessons(entry)
      .map((l, i) => ({ key: l.key, name: names[i].trim() }))
      .filter((l) => l.name);
  }
  if (type === "asset") {
    out.title = doc.title.trim();
    out.description = doc.description.trim();
    out.attribution = doc.attribution.trim();
  }
  return out;
}

export function hasText(doc: TranslationDoc): boolean {
  return (
    !!(doc.meaning || doc.name || doc.description || doc.title || doc.attribution) ||
    doc.notes.some((n) => n.label || n.text) ||
    doc.examples.some((e) => e.translation) ||
    doc.lessons.some((l) => l.name)
  );
}

const comparable = (doc: TranslationDoc) => JSON.stringify({ ...doc, source: undefined });

export interface PlannedText {
  op: "create" | "update" | "delete";
  entity_type: "translation";
  entity_id: string;
  data: TranslationDoc | null;
}

/**
 * The proposal change a draft amounts to, or null when it changes nothing.
 * ``confirm`` re-submits an unchanged text as still correct (clears "outdated").
 */
export function plannedChange(entry: EntryText, lang: string, draft: TranslationDoc, confirm = false): PlannedText | null {
  const current = entry.translations[lang];
  const stored = current?.data ?? null;
  const next = normalise(entry, draft, lang);
  if (!stored) return hasText(next) ? { op: "create", entity_type: "translation", entity_id: current.id, data: next } : null;
  if (!hasText(next)) return { op: "delete", entity_type: "translation", entity_id: current.id, data: null };
  // Confirming also drops texts of parts the entry no longer has.
  if (!confirm && comparable(next) === comparable(normalise(entry, stored, lang))) return null;
  return { op: "update", entity_type: "translation", entity_id: current.id, data: next };
}
