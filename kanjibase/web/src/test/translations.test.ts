import { describe, expect, it } from "vitest";
import type { EntryText, TranslationDoc } from "../api/types";
import { emptyTranslation, exampleTexts, normalise, plannedChange } from "../lib/translations";

const word = (hr: TranslationDoc | null, extra: Partial<EntryText["translations"][string]> = {}): EntryText => ({
  id: "w",
  type: "vocab",
  key: "一",
  revision_id: 1,
  entry: { tango: "一<いち>", examples: [{ text: "一つ。" }, { text: "一つ。" }, { text: "一番。" }], notes: [{ format: "plain" }] },
  translations: {
    hr: { id: "t-hr", data: hr, exists: !!hr?.meaning, missing: [], outdated: false, orphans: [], complete: false, ...extra },
  },
});

const hr = (change: Partial<TranslationDoc>): TranslationDoc => ({ ...emptyTranslation({ id: "w", type: "vocab" }, "hr"), ...change });

describe("translation drafts", () => {
  it("lays example translations along the sentences, duplicates kept apart", () => {
    const doc = hr({ examples: [{ text: "一つ。", translation: "A" }, { text: "一つ。", translation: "B" }, { text: "gone", translation: "C" }] });
    expect(exampleTexts(word(doc), doc)).toEqual(["A", "B", ""]);
    expect(normalise(word(doc), doc, "hr").examples).toEqual([
      { text: "一つ。", translation: "A" },
      { text: "一つ。", translation: "B" },
    ]);
  });

  it("creates, updates and deletes", () => {
    expect(plannedChange(word(null), "hr", hr({ meaning: " jedan " }))).toEqual({
      op: "create",
      entity_type: "translation",
      entity_id: "t-hr",
      data: hr({ meaning: "jedan" }),
    });
    expect(plannedChange(word(null), "hr", hr({}))).toBeNull();
    const stored = hr({ meaning: "jedan", source: "abc" });
    expect(plannedChange(word(stored), "hr", { ...stored })).toBeNull();
    expect(plannedChange(word(stored), "hr", { ...stored, meaning: "jedan, prvi" })?.op).toBe("update");
    expect(plannedChange(word(stored), "hr", { ...stored, meaning: "" })).toMatchObject({ op: "delete", data: null });
  });

  it("confirms an unchanged text and drops left-over ones", () => {
    const stored = hr({ meaning: "jedan", examples: [{ text: "gone", translation: "C" }], source: "old" });
    const entry = word(stored, { outdated: true, orphans: ["examples:gone"] });
    expect(plannedChange(entry, "hr", stored)).toBeNull();
    expect(plannedChange(entry, "hr", stored, true)).toMatchObject({ op: "update", data: hr({ meaning: "jedan" }) });
  });

  it("keeps notes by position and trims empty trailing ones", () => {
    const doc = hr({ meaning: "x", notes: [{ label: "", text: "" }, { label: "extra", text: "beyond the entry" }] });
    expect(normalise(word(doc), doc, "hr").notes).toEqual([]);
  });
});
