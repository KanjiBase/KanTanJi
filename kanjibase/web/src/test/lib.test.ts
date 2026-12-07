import { parse, reading, surface } from "../lib/furigana";
import { diffChars } from "../lib/textdiff";
import { docDiff, fieldAt, inConflict, withFieldAt } from "../lib/docdiff";
import { parseReadings } from "../lib/readings";
import { computeChanges, emptyKanji, withHome, wordHome, type WordRow } from "../components/editor";
import { computeKanaChanges } from "../pages/Kana";
import { fixFindingsUrl, involvedIds, MAX_EDIT } from "../pages/FixFindings";
import type { Finding } from "../api/types";
import type { Entity, KanjiData, VocabData } from "../api/types";

describe("furigana", () => {
  it("parses per-character and group readings like the server", () => {
    expect(surface("一<いち>年<ねん>生<せい>")).toBe("一年生");
    expect(reading("一<いち>年<ねん>生<せい>")).toBe("いちねんせい");
    const group = parse("<大人><おとな>");
    expect(group.segments).toEqual([{ base: "大人", ruby: "おとな", group: true }]);
    expect(reading("大＜だい＞学<がく>")).toBe("だいがく");
  });
  it("reports broken markup", () => {
    expect(parse("一<いち").errors).toHaveLength(1);
    expect(parse("<いち>").errors).toHaveLength(1);
    expect(parse("一>").errors).toHaveLength(1);
  });
});

describe("diffs", () => {
  it("diffs characters", () => {
    expect(diffChars("vlak", "vlaky")).toEqual([
      { kind: "same", text: "vlak" },
      { kind: "add", text: "y" },
    ]);
  });
  it("diffs documents field by field", () => {
    const d = docDiff({ meaning: { cs: "a" }, onyomi: ["イチ"] }, { meaning: { cs: "b", en: "one" }, onyomi: ["イチ", "イツ"] });
    expect(d.map((x) => x.field)).toEqual(["meaning.cs", "meaning.en", "onyomi"]);
    expect(d[2].added).toEqual([{ text: "イツ", significance: 0 }]);
  });

  it("ignores readings that only changed their stored form", () => {
    expect(docDiff({ onyomi: ["イチ"] }, { onyomi: [{ text: "イチ", significance: 0 }] })).toEqual([]);
    const [d] = docDiff({ onyomi: ["イチ", "イツ"] }, { onyomi: [{ text: "イチ", significance: 0 }, { text: "イツ", significance: 1 }] });
    expect(d.added).toEqual([{ text: "イツ", significance: 1 }]);
    expect(d.removed).toEqual([{ text: "イツ", significance: 0 }]);
  });
});

describe("readings", () => {
  it("keeps the importance of readings that stay", () => {
    expect(parseReadings("ヒャク、ビャク, ピャク", [{ text: "ビャク", significance: 1 }])).toEqual([
      { text: "ヒャク", significance: 0 },
      { text: "ビャク", significance: 1 },
      { text: "ピャク", significance: 0 },
    ]);
    expect(parseReadings("もう.し-", [])).toEqual([{ text: "もう・し-", significance: 0 }]);
  });
});

describe("editor change set", () => {
  const kanji: Entity<KanjiData> = {
    id: "k1",
    type: "kanji",
    key: "一",
    data: { ...emptyKanji("一"), meaning: { cs: "jedna" } },
    revision_id: 1,
    created_revision_id: 1,
  };
  const word = (id: string, tango: string, position: number): Entity<VocabData> => ({
    id,
    type: "vocab",
    key: tango,
    data: { kanji: "一", tango, meaning: { cs: "x" }, labels: [], examples: [], significance: 0, position, notes: [], anki_guid: "g" },
    revision_id: 1,
    created_revision_id: 1,
  });
  const words = [word("w1", "一<いち>", 0), word("w2", "一<ひと>つ", 1)];
  const rows = (): WordRow[] => words.map((w) => ({ id: w.id, isNew: false, removed: false, data: structuredClone(w.data) }));

  it("is empty when nothing changed", () => {
    expect(computeChanges(kanji, kanji.data, words, rows(), [], "k1")).toEqual([]);
  });

  it("anchors a word without kanji to the kanji it was added under", () => {
    const r = [...rows(), { id: "w3", isNew: true, removed: false, data: { ...words[0].data, tango: "あっさり", position: 2 } }];
    const changes = computeChanges(kanji, kanji.data, words, r, [], "k1");
    expect(changes.map((c) => c.entity_id)).toEqual(["w3"]);
    const data = changes[0].data as unknown as VocabData;
    expect([data.kanji, data.anchor]).toEqual([null, kanji.data.char]);
  });

  it("clears the anchor when a kana word gains a kanji", () => {
    const kana = { ...words[0], data: { ...words[0].data, kanji: null, anchor: kanji.data.char, tango: "あっさり" } };
    const row = { id: kana.id, isNew: false, removed: false, data: { ...kana.data, tango: words[0].data.tango } };
    const data = computeChanges(kanji, kanji.data, [kana], [row], [], "k1")[0].data as unknown as VocabData;
    expect([data.kanji, data.anchor]).toEqual([kanji.data.char, null]);
  });

  it("leaves a stored kana word alone", () => {
    const kana = { ...words[0], data: { ...words[0].data, kanji: null, anchor: kanji.data.char, tango: "あっさり" } };
    const row = { id: kana.id, isNew: false, removed: false, data: structuredClone(kana.data) };
    expect(computeChanges(kanji, kanji.data, [kana], [row], [], "k1")).toEqual([]);
  });

  it("moves a word to another kanji without renumbering the rest", () => {
    const r = rows();
    r[0] = { ...r[0], data: { ...r[0].data, kanji: "二" } };
    const changes = computeChanges(kanji, kanji.data, words, r, [], "k1");
    expect(changes.map((c) => c.entity_id)).toEqual(["w1", "w2"]);
    const moved = changes[0].data as unknown as VocabData;
    // The server places it at the end of its new kanji's list.
    expect([moved.kanji, moved.position]).toEqual(["二", words[0].data.position]);
    expect((changes[1].data as unknown as VocabData).position).toBe(0);
  });

  it("moves a kana word by its anchor", () => {
    const kana = { ...words[0], data: { ...words[0].data, kanji: null, anchor: kanji.data.char, tango: "あっさり" } };
    const row = { id: kana.id, isNew: false, removed: false, data: withHome(kana.data, "味") };
    const data = computeChanges(kanji, kanji.data, [kana], [row], [], "k1")[0].data as unknown as VocabData;
    expect([data.kanji, data.anchor]).toEqual([null, "味"]);
    expect(wordHome(data)).toBe("味");
  });

  it("keeps a word here when its kanji is cleared", () => {
    const r = rows();
    r[0] = { ...r[0], data: withHome(r[0].data, null) };
    expect(computeChanges(kanji, kanji.data, words, r, [], "k1")).toEqual([]);
  });

  it("proposes only what changed on the kana page", () => {
    const stored = [{ id: "w1", data: { ...words[0].data, kanji: null, tango: "あっさり" } }];
    const row = { id: "w1", isNew: false, removed: false, data: structuredClone(stored[0].data) };
    expect(computeKanaChanges(stored, [row])).toEqual([]);
    const anchored = { ...row, data: { ...row.data, anchor: "味" } };
    const added = { id: "w2", isNew: true, removed: false, data: { ...row.data, tango: "しっかり" } };
    expect(computeKanaChanges(stored, [anchored, added]).map((c) => `${c.op}:${c.entity_id}`)).toEqual(["update:w1", "create:w2"]);
    expect(computeKanaChanges(stored, [{ ...row, removed: true }]).map((c) => c.op)).toEqual(["delete"]);
  });

  it("creates, updates, deletes and renumbers", () => {
    const r = rows();
    r[0].removed = true;
    r.push({ id: "w3", isNew: true, removed: false, data: { ...words[0].data, tango: "一<いっ>回<かい>", anki_guid: null } });
    r.push({ id: "w4", isNew: true, removed: false, data: { ...words[0].data, tango: "  " } });
    const changes = computeChanges(kanji, { ...kanji.data, meaning: { cs: "jedna, první" } }, words, r, [], "k1");
    expect(changes.map((c) => `${c.op}:${c.entity_type}:${c.entity_id}`)).toEqual([
      "update:kanji:k1",
      "delete:vocab:w1",
      "update:vocab:w2",
      "create:vocab:w3",
    ]);
    // w2 moved to position 0 after w1 was removed; blank rows are ignored.
    expect((changes[2].data as unknown as VocabData).position).toBe(0);
  });

  it("creates the kanji when there is no original", () => {
    const changes = computeChanges(null, { ...emptyKanji("二") }, [], [], [], "new-id");
    expect(changes).toEqual([{ op: "create", entity_type: "kanji", entity_id: "new-id", data: emptyKanji("二") }]);
  });
});

describe("editing findings from Data health", () => {
  const finding = (id: string, entity_id: string, related: string[] = []): Finding => ({
    id, rule: "vocab.duplicate", severity: "error", entity_type: "vocab", entity_id, key: "一", field: null, message: "", fix: null, related,
  });

  it("collects each word and its related ones once, in order", () => {
    expect(involvedIds([finding("a", "w2", ["w1"]), finding("b", "w1", ["w2", "w3"])])).toEqual(["w2", "w1", "w3"]);
  });

  it("caps how many findings one edit link carries", () => {
    const ids = Array.from({ length: MAX_EDIT + 5 }, (_, i) => `f${i}`);
    expect(fixFindingsUrl(ids).split(",")).toHaveLength(MAX_EDIT);
  });
});

describe("conflict paths", () => {
  const head = { char: "一", meaning: { cs: "jedna", en: "one" } };
  const proposed = { char: "一", meaning: { cs: "první", en: "one" } };

  it("reads and writes one language of a dict field", () => {
    expect(fieldAt(proposed, "meaning.cs")).toBe("první");
    expect(fieldAt(head, "char")).toBe("一");
    const doc = withFieldAt(head, "meaning.cs", fieldAt(proposed, "meaning.cs"));
    expect(doc).toEqual({ char: "一", meaning: { cs: "první", en: "one" } });
    expect(head.meaning.cs).toBe("jedna");
  });

  it("removes a language the chosen side lacks", () => {
    expect(withFieldAt(head, "meaning.en", undefined)).toEqual({ char: "一", meaning: { cs: "jedna" } });
  });

  it("marks only the conflicting language's row", () => {
    expect(inConflict("meaning.cs", ["meaning.cs"])).toBe(true);
    expect(inConflict("meaning.en", ["meaning.cs"])).toBe(false);
    expect(inConflict("meaning.en", ["meaning"])).toBe(true);
  });
});
