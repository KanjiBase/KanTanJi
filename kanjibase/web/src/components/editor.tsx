import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiUrl, get, getGuestName, post, query, setGuestName } from "../api/client";
import type {
  AssetData,
  ChangeInput,
  Delta,
  Entity,
  Example,
  Finding,
  KanjiData,
  KanjidicEntry,
  Meta,
  Note,
  ProposalSummary,
  Reading,
  VocabData,
  WordReading,
} from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { useContentLanguages, useMeaningLabel } from "../lib/languages";
import { isKanji, parse, surface } from "../lib/furigana";
import { normalizeKanji, parseReadings } from "../lib/readings";
import { Cell, ErrorBox, Ruby, SeverityPills, useToast } from "./ui";
import { FindingRow } from "./findings";

export interface WordRow {
  /** Entity id: existing words keep theirs, new words get one now so checks
   * and fixes can point at them before they exist. */
  id: string;
  isNew: boolean;
  removed: boolean;
  data: VocabData;
}

export interface PendingAsset {
  id: string;
  data: AssetData;
  previewUrl: string;
}

export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function emptyKanji(char = ""): KanjiData {
  return { char, meaning: {}, onyomi: [], kunyomi: [], radical: null, significance: 0, notes: [], tags: [] };
}

export function emptyWord(char: string | null, position: number): VocabData {
  return { kanji: char, tango: "", meaning: {}, labels: [], examples: [], significance: 0, position, notes: [], anki_guid: null };
}

/** Kanji whose page lists a word: the one it is written with, or its anchor. */
export const wordHome = (d: Partial<VocabData> | null | undefined): string | null => d?.kanji || d?.anchor || null;

/** Lists the word under another kanji: words written with kanji take it as their
 * kanji, words in kana as their anchor (the two never go together). */
export function withHome(d: VocabData, home: string | null): VocabData {
  const kana = !Array.from(surface(d.tango)).some(isKanji);
  if (kana) return { ...d, kanji: null, anchor: home };
  return { ...d, kanji: home, ...(d.anchor ? { anchor: null } : {}) };
}

export function useDebounced<T>(value: T, ms: number): T {
  const [out, setOut] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setOut(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return out;
}

export const IMPORTANCE = ["normal", "advanced (−)", "rare (−−)"];

/** What each importance level means, and how the sheet writes it (trailing dashes on the key). */
const IMPORTANCE_HELP = [
  "Core word, learn it with the kanji.",
  "Less important word: one dash in the sheet (tango-).",
  "Rare word: two dashes in the sheet (tango--).",
];

/** Words carry their importance as a left bar, as on the printed sheets:
 * dark for core words, lighter for less important ones. */
export const importanceClass = (significance: number) => `imp-${Math.min(Math.max(significance, 0), 2)}`;

export function importanceTitle(significance: number, t: (s: string) => string): string {
  const level = Math.min(Math.max(significance, 0), 2);
  return `${t("Importance")}: ${t(IMPORTANCE[level])} — ${t(IMPORTANCE_HELP[level])}`;
}

/** Key to the left bars of a word list. */
export function ImportanceLegend() {
  const { t } = useI18n();
  return (
    <span className="importance-legend faint" title={t("The left bar of a word shows its importance.")}>
      {IMPORTANCE.map((label, i) => (
        <span key={label} className={importanceClass(i)} title={importanceTitle(i, t)}>
          {t(label)}
        </span>
      ))}
    </span>
  );
}

function ImportanceSelect({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const { t } = useI18n();
  return (
    <label className="row faint">
      {t("Importance")}
      <select className="select" style={{ width: "auto" }} value={value} onChange={(e) => onChange(Number(e.target.value))}>
        {IMPORTANCE.map((label, i) => (
          <option key={label} value={i}>
            {t(label)}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Text field that shows a list joined by "、" and splits it back on blur;
 * below it, one chip per reading that cycles its importance. */
function ReadingsInput({ value, onChange, label, placeholder }: { value: Reading[]; onChange: (v: Reading[]) => void; label: string; placeholder: string }) {
  const { t } = useI18n();
  const joined = value.map((r) => r.text).join("、");
  const [text, setText] = useState(joined);
  useEffect(() => setText(joined), [joined]);
  return (
    <div className="stack" style={{ gap: 4 }}>
      <label className="field">
        <span>{label}</span>
        <input
          className="input jp"
          value={text}
          placeholder={placeholder}
          onChange={(e) => setText(e.target.value)}
          onBlur={() => onChange(parseReadings(text, value))}
        />
      </label>
      {value.length > 1 && (
        <div className="row" style={{ gap: 4 }} aria-label={t("Importance of readings")}>
          {value.map((r, i) => (
            <button
              key={`${r.text}-${i}`}
              type="button"
              className={`btn small ${r.significance ? "ghost minor" : ""}`}
              title={t("Importance") + ": " + t(IMPORTANCE[r.significance] ?? IMPORTANCE[2])}
              onClick={() => onChange(value.map((x, j) => (j === i ? { ...x, significance: (x.significance + 1) % 3 } : x)))}
            >
              <span className="jp">{r.text}</span>
              {r.significance > 0 && <span className="faint"> {"−".repeat(r.significance)}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Headings the sheets use, offered so the same kind of note is always called the same. */
export const NOTE_HEADINGS = ["備考", "注意"] as const;
const NOTE_HEADINGS_ID = "note-headings";

/** Free-form notes (the sheets' extra columns such as 備考). */
function NotesEditor({ notes, onChange, disabled = false }: { notes: Note[]; onChange: (v: Note[]) => void; disabled?: boolean }) {
  const { t } = useI18n();
  const set = (i: number, patch: Partial<Note>) => onChange(notes.map((n, j) => (j === i ? { ...n, ...patch } : n)));
  return (
    <div className="stack" style={{ gap: 6 }}>
      {notes.map((note, i) => (
        <div key={i} className="stack panel" style={{ gap: 4, padding: 8 }}>
          <div className="row" style={{ alignItems: "flex-start" }}>
            <input
              className="input jp"
              style={{ flex: 1, width: "auto" }}
              value={note.label}
              list={NOTE_HEADINGS_ID}
              placeholder={t("Note heading (optional)")}
              aria-label={t("Note heading (optional)")}
              disabled={disabled}
              onChange={(e) => set(i, { label: e.target.value })}
            />
            <button type="button" className="btn small ghost danger" disabled={disabled} onClick={() => onChange(notes.filter((_, j) => j !== i))} aria-label={t("Remove note")}>
              ✕
            </button>
          </div>
          <textarea
            className="textarea jp"
            style={{ minHeight: 60 }}
            value={note.text}
            placeholder={t("Note")}
            aria-label={t("Note")}
            disabled={disabled}
            onChange={(e) => set(i, { text: e.target.value })}
          />
          <div className="row">
            <label className="check faint">
              <input type="checkbox" checked={note.format === "markdown"} disabled={disabled} onChange={(e) => set(i, { format: e.target.checked ? "markdown" : "plain" })} />
              <span>Markdown</span>
            </label>
            <ImportanceSelect value={note.significance ?? 0} onChange={(significance) => set(i, { significance })} />
          </div>
        </div>
      ))}
      <datalist id={NOTE_HEADINGS_ID}>
        {NOTE_HEADINGS.map((h) => (
          <option key={h} value={h} />
        ))}
      </datalist>
      <div className="row" style={{ gap: 4 }}>
        {NOTE_HEADINGS.map((label) => (
          <button key={label} type="button" className="btn small jp" disabled={disabled} onClick={() => onChange([...notes, { label, text: "", format: "plain", significance: 0 }])}>
            + {label}
          </button>
        ))}
        <button type="button" className="btn small" disabled={disabled} onClick={() => onChange([...notes, { label: "", text: "", format: "plain", significance: 0 }])}>
          {t("Add note")}
        </button>
      </div>
    </div>
  );
}

/** Tags filled from the Genki / JLPT / WaniKani lists (kanjibase backfill-tags). */
export const MANAGED_TAG = /^(genki|jlpt|wk):/;

/** A tag as people read it: jlpt:N3 → JLPT N3, wk:13 → WaniKani level 13,
 * genki:L03 → Genki lesson 3; free tags as written. */
export function tagName(tag: string, t: (s: string, v?: Record<string, string | number>) => string): string {
  const [source, value = ""] = tag.split(/:(.*)/s);
  if (source === "jlpt" && value) return `JLPT ${value}`;
  if (source === "wk" && /^\d+$/.test(value)) return t("WaniKani level {n}", { n: Number(value) });
  if (source === "genki" && /^L\d+$/i.test(value)) return t("Genki lesson {n}", { n: Number(value.slice(1)) });
  return tag;
}

/** Read-only tag chips; each opens the list of entries with that tag. Drawn as
 * links (outlined) so they don't read as word properties (filled label chips). */
export function TagChips({ tags }: { tags?: string[] }) {
  const { t } = useI18n();
  if (!tags?.length) return null;
  return (
    <span className="tag-chips">
      {tags.map((tag) => (
        <Link
          key={tag}
          to={`/?tag=${encodeURIComponent(tag)}`}
          className={`tag-link ${MANAGED_TAG.test(tag) ? "managed" : ""}`}
          title={`${t("Open every entry tagged {tag}", { tag })}${MANAGED_TAG.test(tag) ? ` · ${t("From the Genki / JLPT / WaniKani lists")}` : ""}`}
        >
          {tagName(tag, t)}
        </Link>
      ))}
    </span>
  );
}

/** Tag chips: list-managed ones highlighted, free tags typed in (Enter or comma adds). */
export function TagsInput({ tags, onChange, disabled = false }: { tags: string[]; onChange: (v: string[]) => void; disabled?: boolean }) {
  const { t } = useI18n();
  const [draft, setDraft] = useState("");
  const add = () => {
    const tag = draft.trim().replace(/\s+/g, " ");
    if (tag && !tags.includes(tag)) onChange([...tags, tag]);
    setDraft("");
  };
  return (
    <div className="row" style={{ gap: 4, alignItems: "center" }} aria-label={t("Tags")}>
      {tags.map((tag) => (
        <span key={tag} className={`pill ${MANAGED_TAG.test(tag) ? "indigo" : ""}`} title={MANAGED_TAG.test(tag) ? `${tag} · ${t("From the Genki / JLPT / WaniKani lists")}` : undefined}>
          {tagName(tag, t)}
          {!disabled && (
            <button type="button" className="btn small ghost" style={{ padding: "0 2px", minHeight: 0 }} onClick={() => onChange(tags.filter((x) => x !== tag))} aria-label={t("Remove tag {tag}", { tag })}>
              ✕
            </button>
          )}
        </span>
      ))}
      {!disabled && (
        <input
          className="input"
          style={{ width: 140 }}
          value={draft}
          placeholder={t("Add tag")}
          aria-label={t("Add tag")}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={add}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              add();
            }
          }}
        />
      )}
    </div>
  );
}

function DictionarySuggestions({ tango, onPick }: { tango: string; onPick: (markup: string, irregular: boolean) => void }) {
  const { t } = useI18n();
  const word = useDebounced(surface(tango), 400);
  const suggestions = useQuery({
    queryKey: ["reference", "word", word],
    queryFn: () => get<{ readings: WordReading[] }>(`/reference/word${query({ surface: word })}`),
    enabled: word.length > 0 && /[一-龯㐀-䶿々]/u.test(word),
    staleTime: Infinity,
  });
  const readings = suggestions.data?.readings ?? [];
  if (!readings.length) return null;
  const current = tango.replace(/＜/g, "<").replace(/＞/g, ">");
  return (
    <div className="suggest" aria-label={t("Dictionary readings")}>
      <span className="faint">{t("Dictionary")}:</span>
      {readings.slice(0, 5).map((r) => (
        <button
          key={r.reading}
          type="button"
          className={`btn small ${r.furigana === current ? "primary" : ""}`}
          onClick={() => onPick(r.furigana, r.irregular)}
          title={r.irregular ? t("Irregular reading (whole word)") : undefined}
        >
          <Ruby text={r.furigana} />
          {r.irregular && <span className="label-chip fukisokuna">!</span>}
        </button>
      ))}
    </div>
  );
}

export function WordEditor({
  row,
  index,
  count,
  meta,
  issues,
  onChange,
  onMove,
  homeField = false,
  home = null,
  removable,
}: {
  row: WordRow;
  index: number;
  count: number;
  meta?: Meta;
  issues: Finding[];
  onChange: (row: WordRow) => void;
  /** Without it the word is edited on its own: no reordering, no removing. */
  onMove?: (delta: number) => void;
  /** Show the kanji the word is listed under, to move it to another one. */
  homeField?: boolean;
  /** Kanji the word is listed under now; another one typed in moves it there. */
  home?: string | null;
  /** Offer Remove/Keep; defaults to on when the word is part of a reorderable list. */
  removable?: boolean;
}) {
  const { t } = useI18n();
  const { languages } = useContentLanguages();
  const meaningLabel = useMeaningLabel();
  const d = row.data;
  const set = (patch: Partial<VocabData>) => onChange({ ...row, data: { ...d, ...patch } });
  const parsed = parse(d.tango);
  const [open, setOpen] = useState(row.isNew || d.examples.length > 0 || d.notes.length > 0);
  const kana = !Array.from(surface(d.tango)).some(isKanji);
  const target = wordHome(d);
  const moving = homeField && !row.isNew && !row.removed && !!target && target !== home;
  // Only a word moving away asks whether its new kanji exists; the server refuses it otherwise.
  const targetEntry = useQuery({
    queryKey: ["kanji", target],
    queryFn: () => get<unknown>(`/kanji/${encodeURIComponent(target!)}`),
    enabled: moving && [...(target ?? "")].length === 1,
    retry: false,
  });

  return (
    <div className={`word-row ${row.removed ? "removed" : ""}`} id={`w-${row.id}`}>
      <div className="stack" style={{ gap: 2 }}>
        {onMove && (
          <>
            <button type="button" className="btn small ghost" disabled={index === 0} onClick={() => onMove(-1)} aria-label={t("Move up")}>
              ↑
            </button>
            <button type="button" className="btn small ghost" disabled={index === count - 1} onClick={() => onMove(1)} aria-label={t("Move down")}>
              ↓
            </button>
          </>
        )}
      </div>
      <div className="stack" style={{ gap: 6 }}>
        <div className="preview">{d.tango ? <Ruby text={d.tango} /> : <span className="faint">{t("New word")}</span>}</div>
        <input
          className="input jp"
          value={d.tango}
          onChange={(e) => set({ tango: e.target.value })}
          placeholder="一<いち>年<ねん>生<せい>"
          aria-label={t("Word with furigana")}
          disabled={row.removed}
          aria-invalid={parsed.errors.length > 0}
        />
        {!row.removed && <DictionarySuggestions tango={d.tango} onPick={(markup, irregular) => set({ tango: markup, labels: irregular && !d.labels.includes("fukisokuna") ? [...d.labels, "fukisokuna"] : d.labels })} />}
        {parsed.errors.length > 0 && <span className="faint" style={{ color: "var(--del)" }}>{parsed.errors[0]}</span>}
      </div>
      <div className="stack" style={{ gap: 6 }}>
        {homeField && (
          <div className="row faint" style={{ gap: 6 }}>
            <label className="row">
              {kana ? t("Anchor kanji") : t("Listed under")}
              <input
                className="input jp"
                style={{ width: "3em", textAlign: "center" }}
                value={target ?? ""}
                disabled={row.removed}
                aria-invalid={moving && targetEntry.isError}
                onChange={(e) => onChange({ ...row, data: withHome(d, [...e.target.value].slice(-1).join("") || null) })}
              />
            </label>
            {moving && (
              <span className="pill indigo">
                {home ? `${home} → ${target}` : `→ ${target}`}
              </span>
            )}
            {moving && targetEntry.isError && (
              <span style={{ color: "var(--del)" }}>{t("Kanji {char} is not in the database yet.", { char: target! })}</span>
            )}
          </div>
        )}
        {languages.map((lang) => (
          <input
            key={lang}
            className="input"
            value={d.meaning[lang] ?? ""}
            placeholder={meaningLabel(lang)}
            aria-label={`${t("Meaning")} ${lang}`}
            disabled={row.removed}
            onChange={(e) => {
              const meaning = { ...d.meaning, [lang]: e.target.value };
              if (!e.target.value) delete meaning[lang];
              set({ meaning });
            }}
          />
        ))}
        <div className="row" style={{ gap: 4 }}>
          {(meta?.labels ?? []).map((label) => (
            <button
              key={label}
              type="button"
              className={`btn small ${d.labels.includes(label) ? "primary" : "ghost"}`}
              aria-pressed={d.labels.includes(label)}
              title={t(`${label}.detail`) === `${label}.detail` ? undefined : t(`${label}.detail`)}
              disabled={row.removed}
              onClick={() => set({ labels: d.labels.includes(label) ? d.labels.filter((l) => l !== label) : [...d.labels, label] })}
            >
              {t(label)}
            </button>
          ))}
        </div>
      </div>
      <div className="stack" style={{ gap: 6 }}>
        {!row.removed && (
          <button type="button" className="btn small ghost" onClick={() => setOpen(!open)} aria-expanded={open}>
            {open ? t("Less") : t("More")}
          </button>
        )}
        {(removable ?? !!onMove) && (
          <button type="button" className={`btn small ${row.removed ? "" : "danger"}`} onClick={() => onChange({ ...row, removed: !row.removed })}>
            {row.removed ? t("Keep") : t("Remove")}
          </button>
        )}
      </div>
      {((open && !row.removed) || issues.length > 0) && (
        <div className="word-more stack" style={{ gap: 6 }}>
          {open && !row.removed && (
            <div className="stack" style={{ gap: 6 }}>
              {d.examples.map((ex, i) => (
                <div key={i} className="row example-edit" style={{ alignItems: "flex-start", flexWrap: "nowrap" }}>
                  <div className="stack" style={{ gap: 4, flex: 1, minWidth: 0 }}>
                    {ex.text && parse(ex.text).segments.some((s) => s.ruby) && (
                      <div className="faint">
                        <Ruby text={ex.text} />
                      </div>
                    )}
                    <input
                      className="input jp"
                      value={ex.text}
                      placeholder={t("Example sentence")}
                      aria-label={t("Example sentence")}
                      onChange={(e) => set({ examples: d.examples.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)) })}
                    />
                    <input
                      className="input"
                      value={ex.translation}
                      placeholder={t("Translation")}
                      aria-label={t("Translation")}
                      onChange={(e) => set({ examples: d.examples.map((x, j) => (j === i ? { ...x, translation: e.target.value } : x)) })}
                    />
                  </div>
                  <button type="button" className="btn small ghost danger" onClick={() => set({ examples: d.examples.filter((_, j) => j !== i) })} aria-label={t("Remove example")}>
                    ✕
                  </button>
                </div>
              ))}
              <div className="row">
                <button type="button" className="btn small" onClick={() => set({ examples: [...d.examples, { text: "", translation: "" } as Example] })}>
                  {t("Add example")}
                </button>
                <ImportanceSelect value={d.significance} onChange={(significance) => set({ significance })} />
              </div>
              <NotesEditor notes={d.notes} onChange={(notes) => set({ notes })} />
              <TagsInput tags={d.tags ?? []} onChange={(tags) => set({ tags })} />
            </div>
          )}
          {issues.length > 0 && (
            <div className="stack" style={{ gap: 2 }}>
              {issues.map((f) => (
                <span key={f.id} className="row faint" style={{ gap: 6 }}>
                  <span className={`dot ${f.severity}`} /> {f.message}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function AssetAttach({ onAdd, targets }: { onAdd: (a: PendingAsset) => void; targets: { id: string; label: string; type: "kanji" | "vocab" }[] }) {
  const { t } = useI18n();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [license, setLicense] = useState("unknown");
  const [attribution, setAttribution] = useState("");
  const [target, setTarget] = useState(targets[0]?.id ?? "");
  const [role, setRole] = useState("illustration");
  const upload = useMutation({
    mutationFn: async () => {
      const form = new FormData();
      form.append("file", file!);
      return api<{ file: string; mime: string; size: number }>("/files", { method: "POST", body: form });
    },
    onSuccess: (stored) => {
      const link = targets.find((x) => x.id === target)!;
      onAdd({
        id: crypto.randomUUID(),
        previewUrl: apiUrl(`/files/${stored.file}`),
        data: {
          title: title || file!.name,
          description,
          license,
          attribution,
          source_url: "",
          file: stored.file,
          mime: stored.mime,
          size: stored.size,
          links: [{ entity_type: link.type, entity_id: link.id, role }],
        },
      });
      setFile(null);
      setTitle("");
      setDescription("");
    },
  });
  return (
    <div className="stack">
      <label className="field">
        <span>{t("File (image, audio or PDF, up to 10 MB)")}</span>
        <input type="file" accept="image/*,audio/*,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </label>
      <div className="row">
        <label className="field" style={{ flex: 2 }}>
          <span>{t("Title")}</span>
          <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="field" style={{ flex: 1 }}>
          <span>{t("Attach to")}</span>
          <select className="select" value={target} onChange={(e) => setTarget(e.target.value)}>
            {targets.map((x) => (
              <option key={x.id} value={x.id}>
                {x.label}
              </option>
            ))}
          </select>
        </label>
        <label className="field" style={{ flex: 1 }}>
          <span>{t("Use")}</span>
          <select className="select" value={role} onChange={(e) => setRole(e.target.value)}>
            {["illustration", "stroke-order", "mnemonic", "audio", "worksheet"].map((r) => (
              <option key={r} value={r}>
                {t(r)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label className="field">
        <span>{t("Description")}</span>
        <input className="input" value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      <div className="row">
        <label className="field" style={{ flex: 1 }}>
          <span>{t("Licence")}</span>
          <select className="select" value={license} onChange={(e) => setLicense(e.target.value)}>
            {(meta.data?.licenses ?? ["unknown"]).map((l) => (
              <option key={l} value={l}>
                {t(`license.${l}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="field" style={{ flex: 2 }}>
          <span>{t("Author / source")}</span>
          <input className="input" value={attribution} onChange={(e) => setAttribution(e.target.value)} />
        </label>
      </div>
      <span className="hint faint">{t("Assets with an unknown licence are kept but left out of downloads until the licence is cleared.")}</span>
      <ErrorBox error={upload.error} />
      <div>
        <button type="button" className="btn" disabled={!file || upload.isPending} onClick={() => upload.mutate()}>
          {upload.isPending ? t("Uploading…") : t("Add to proposal")}
        </button>
      </div>
    </div>
  );
}

/** Build the proposed changes from the edited state. */
export function computeChanges(
  original: Entity<KanjiData> | null,
  kanji: KanjiData,
  originalWords: Entity<VocabData>[],
  rows: WordRow[],
  assets: PendingAsset[],
  kanjiId: string,
): ChangeInput[] {
  const changes: ChangeInput[] = [];
  if (!original) changes.push({ op: "create", entity_type: "kanji", entity_id: kanjiId, data: kanji as unknown as Record<string, unknown> });
  else if (!same(normalizeKanji(original.data), kanji)) changes.push({ op: "update", entity_type: "kanji", entity_id: original.id, data: kanji as unknown as Record<string, unknown> });
  const byId = new Map(originalWords.map((w) => [w.id, w]));
  let position = 0;
  for (const row of rows) {
    if (row.removed) {
      if (!row.isNew) changes.push({ op: "delete", entity_type: "vocab", entity_id: row.id });
      continue;
    }
    if (!row.data.tango.trim()) continue;
    // A word without kanji added here is anchored to this kanji. Keys are only
    // overwritten, never added or reordered, so untouched rows still compare equal.
    // A word moved to another kanji keeps its position: the server puts it at
    // the end of its new kanji's list.
    const before = byId.get(row.id);
    const target = row.isNew || !before ? kanji.char : wordHome(row.data) || kanji.char;
    const moved = target !== kanji.char;
    const data = { ...withHome(row.data, target), position: moved ? before!.data.position : position++ };
    if (row.isNew || !before) changes.push({ op: "create", entity_type: "vocab", entity_id: row.id, data: data as unknown as Record<string, unknown> });
    else if (!same(before.data, data)) changes.push({ op: "update", entity_type: "vocab", entity_id: row.id, data: data as unknown as Record<string, unknown> });
  }
  for (const asset of assets) changes.push({ op: "create", entity_type: "asset", entity_id: asset.id, data: asset.data as unknown as Record<string, unknown> });
  return changes;
}

/** A kanji's own fields: meanings, readings, importance and notes. */
export function KanjiFields({ kanji, onChange, kanjidic }: { kanji: KanjiData; onChange: (k: KanjiData) => void; kanjidic?: KanjidicEntry | null }) {
  const { t } = useI18n();
  const { languages } = useContentLanguages();
  const meaningLabel = useMeaningLabel();
  const setMeaning = (lang: string, value: string) => {
    const meaning = { ...kanji.meaning, [lang]: value };
    if (!value) delete meaning[lang];
    onChange({ ...kanji, meaning });
  };
  return (
    <div className="stack" style={{ flex: 1, gap: 10 }}>
      <div className="row">
        {languages.map((lang) => (
          <label key={lang} className="field" style={{ flex: 1, minWidth: 180 }}>
            <span>{meaningLabel(lang)}</span>
            <input className="input" value={kanji.meaning[lang] ?? ""} onChange={(e) => setMeaning(lang, e.target.value)} />
          </label>
        ))}
      </div>
      <div className="row">
        <div style={{ flex: 1, minWidth: 180 }}>
          <ReadingsInput label={t("On'yomi (katakana)")} placeholder="イチ、イツ" value={kanji.onyomi} onChange={(onyomi) => onChange({ ...kanji, onyomi })} />
        </div>
        <div style={{ flex: 1, minWidth: 180 }}>
          <ReadingsInput label={t("Kun'yomi (hiragana, ・ before okurigana)")} placeholder="ひと・つ" value={kanji.kunyomi} onChange={(kunyomi) => onChange({ ...kanji, kunyomi })} />
        </div>
      </div>
      {kanjidic && (kanjidic.on.length > 0 || kanjidic.kun.length > 0) && (
        <div className="row faint">
          {t("KANJIDIC2")}: <span className="jp">{[...kanjidic.on, ...kanjidic.kun.map((k) => k.replace("-", "～"))].join("、")}</span>
          <button
            type="button"
            className="btn small"
            onClick={() =>
              onChange({
                ...kanji,
                onyomi: kanjidic.on.map((text) => ({ text, significance: 0 })),
                kunyomi: kanjidic.kun.map((k) => ({ text: k.replace("-", "～"), significance: 0 })),
              })
            }
          >
            {t("Use these")}
          </button>
        </div>
      )}
      <label className="check">
        <input type="checkbox" checked={kanji.significance > 0} onChange={(e) => onChange({ ...kanji, significance: e.target.checked ? 1 : 0 })} />
        <span>
          {t("Keep out of generated material")}
          <div className="faint">{t("The kanji stays in the data but is not put into packs (the sheets' “kanji-”).")}</div>
        </span>
      </label>
      <div className="stack" style={{ gap: 4 }}>
        <span className="muted">{t("Notes")}</span>
        <NotesEditor notes={kanji.notes} onChange={(notes) => onChange({ ...kanji, notes })} />
      </div>
      <div className="stack" style={{ gap: 4 }}>
        <span className="muted">{t("Tags")}</span>
        <TagsInput tags={kanji.tags ?? []} onChange={(tags) => onChange({ ...kanji, tags })} />
      </div>
    </div>
  );
}

/** The kanji card of the editor. With onCharChange the character itself can be typed (a new kanji). */
export function KanjiPanel({
  kanji,
  onChange,
  kanjidic,
  onCharChange,
}: {
  kanji: KanjiData;
  onChange: (k: KanjiData) => void;
  kanjidic?: KanjidicEntry | null;
  onCharChange?: (char: string) => void;
}) {
  const { t } = useI18n();
  return (
    <section className="panel">
      <div className="row" style={{ alignItems: "flex-start", gap: 18 }}>
        {onCharChange ? (
          <label className="field" style={{ width: 110 }}>
            <span>{t("Kanji")}</span>
            <input
              className="input jp"
              style={{ fontSize: 40, textAlign: "center", fontFamily: "var(--font-glyph)" }}
              value={kanji.char}
              maxLength={2}
              onChange={(e) => onCharChange([...e.target.value].slice(-1).join(""))}
              autoFocus
              aria-invalid={!!kanji.char && [...kanji.char].length !== 1}
            />
          </label>
        ) : (
          <Cell char={kanji.char} size="l" />
        )}
        <KanjiFields kanji={kanji} onChange={onChange} kanjidic={kanjidic} />
      </div>
    </section>
  );
}

export function KanjiEditor({
  original,
  words,
  kanjidic,
  onCancel,
  initialChar = "",
}: {
  initialChar?: string;
  original: Entity<KanjiData> | null;
  words: Entity<VocabData>[];
  kanjidic?: KanjidicEntry | null;
  onCancel: () => void;
}) {
  const { t } = useI18n();
  const { user, isReviewer } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const client = useQueryClient();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  const kanjiId = useRef(original?.id ?? crypto.randomUUID()).current;

  const [kanji, setKanji] = useState<KanjiData>(() => normalizeKanji(structuredClone(original?.data ?? emptyKanji(initialChar))));
  const [rows, setRows] = useState<WordRow[]>(() => words.map((w) => ({ id: w.id, isNew: false, removed: false, data: structuredClone(w.data) })));
  const [assets, setAssets] = useState<PendingAsset[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [guestName, setGuest] = useState(getGuestName());
  const [showAssets, setShowAssets] = useState(false);
  const [mergeNow, setMergeNow] = useState(true);

  const changes = useMemo(() => computeChanges(original, kanji, words, rows, assets, kanjiId), [original, kanji, words, rows, assets, kanjiId]);
  const validChar = [...kanji.char].length === 1;

  // Live quality feedback while editing.
  const debounced = useDebounced(changes, 700);
  const preview = useQuery({
    queryKey: ["preview", debounced],
    queryFn: () => post<Delta>("/checks/preview", { changes: debounced }),
    enabled: debounced.length > 0 && validChar,
    placeholderData: (prev) => prev,
  });
  const introduced = preview.data?.introduced ?? [];
  const resolved = preview.data?.resolved ?? [];
  const issuesFor = (id: string) => introduced.filter((f) => f.entity_id === id);

  const applyFix = (f: Finding) => {
    if (!f.fix?.data) return;
    const data = f.fix.data;
    if (f.entity_type === "kanji") setKanji(data as unknown as KanjiData);
    else setRows((rs) => rs.map((r) => (r.id === f.entity_id ? { ...r, data: data as unknown as VocabData } : r)));
  };

  const submit = useMutation({
    mutationFn: async (mergeNow: boolean) => {
      if (!user) setGuestName(guestName);
      const proposal = await post<ProposalSummary>("/proposals", {
        title,
        description,
        changes,
        author_name: user ? undefined : guestName || undefined,
      });
      if (mergeNow) await post(`/proposals/${proposal.id}/merge`, {});
      return { proposal, mergeNow };
    },
    onSuccess: ({ proposal, mergeNow }) => {
      toast(mergeNow ? t("Merged.") : t("Proposal #{id} opened. A reviewer will look at it.", { id: proposal.id }));
      // A merge can change other kanji's pages too (a word moved there).
      if (mergeNow) void client.invalidateQueries();
      navigate(mergeNow ? `/kanji/${encodeURIComponent(kanji.char)}` : `/proposals/${proposal.id}`);
      if (mergeNow) onCancel();
    },
  });

  const move =(index: number, delta: number) =>
    setRows((rs) => {
      const next = [...rs];
      const [row] = next.splice(index, 1);
      next.splice(index + delta, 0, row);
      return next;
    });

  const targets = [
    { id: kanjiId, label: `${kanji.char || "?"} (${t("kanji")})`, type: "kanji" as const },
    ...rows.filter((r) => !r.removed && r.data.tango).map((r) => ({ id: r.id, label: surface(r.data.tango), type: "vocab" as const })),
  ];

  return (
    <div className="grid2">
      <div className="stack" style={{ gap: 16 }}>
        <KanjiPanel
          kanji={kanji}
          onChange={setKanji}
          kanjidic={kanjidic}
          onCharChange={
            original
              ? undefined
              : (char) => {
                  setKanji({ ...kanji, char });
                  setRows((rs) => rs.map((r) => ({ ...r, data: { ...r.data, kanji: char } })));
                }
          }
        />

        <section className="panel">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 style={{ margin: 0 }}>{t("Words")}</h3>
            <button type="button" className="btn small" onClick={() => setRows([...rows, { id: crypto.randomUUID(), isNew: true, removed: false, data: emptyWord(kanji.char, rows.length) }])}>
              {t("Add a word")}
            </button>
          </div>
          <p className="faint" style={{ margin: "6px 0 0" }}>
            {t("Write furigana after each kanji: 一<いち>年<ねん>. For readings of the whole word use <大人><おとな>.")}
          </p>
          {rows.map((row, i) => (
            <WordEditor
              key={row.id}
              row={row}
              index={i}
              count={rows.length}
              meta={meta.data}
              issues={issuesFor(row.id)}
              onChange={(next) => setRows(rows.map((r) => (r.id === row.id ? next : r)))}
              onMove={(delta) => move(i, delta)}
              homeField={!!original && !row.isNew}
              home={kanji.char}
            />
          ))}
          {!rows.length && <p className="faint">{t("No words yet.")}</p>}
        </section>

        <section className="panel">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 style={{ margin: 0 }}>{t("Attachments")}</h3>
            <button type="button" className="btn small" onClick={() => setShowAssets(!showAssets)} aria-expanded={showAssets}>
              {showAssets ? t("Close") : t("Attach a file")}
            </button>
          </div>
          {assets.map((a) => (
            <div key={a.id} className="row" style={{ marginTop: 10 }}>
              {a.data.mime.startsWith("image/") && <img src={a.previewUrl} alt="" style={{ width: 48, height: 48, objectFit: "cover", borderRadius: 4 }} />}
              <span>{a.data.title}</span>
              <span className="pill">{t(`license.${a.data.license}`)}</span>
              <button type="button" className="btn small ghost danger" onClick={() => setAssets(assets.filter((x) => x.id !== a.id))}>
                {t("Remove")}
              </button>
            </div>
          ))}
          {showAssets && (
            <div style={{ marginTop: 12 }}>
              <AssetAttach targets={targets} onAdd={(a) => setAssets([...assets, a])} />
            </div>
          )}
        </section>
      </div>

      <aside className="stack sticky">
        <section className="panel flush">
          <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--rule)" }} className="row">
            <b style={{ flex: 1 }}>{t("Checks")}</b>
            {preview.isFetching && <span className="faint">{t("checking…")}</span>}
            {preview.data && <SeverityPills counts={preview.data.summary.introduced} />}
          </div>
          {!changes.length ? (
            <div className="faint" style={{ padding: "10px 14px" }}>
              {t("Edit something — problems show up here as you type.")}
            </div>
          ) : (
            <>
              {introduced.map((f) => (
                <FindingRow
                  key={`${f.id}${f.entity_id}`}
                  finding={f}
                  actions={
                    f.fix?.data && (
                      <button type="button" className="btn small" onClick={() => applyFix(f)} title={f.fix.label}>
                        {t("Fix")}
                      </button>
                    )
                  }
                />
              ))}
              {resolved.length > 0 && (
                <div className="ok-box" style={{ margin: 10 }}>
                  {t("This edit fixes {n} existing issue(s).", { n: resolved.length })}
                </div>
              )}
              {!introduced.length && preview.data && <div className="ok-box" style={{ margin: 10 }}>{t("No new issues.")}</div>}
            </>
          )}
        </section>

        <section className="panel stack">
          <b>{t("Propose")}</b>
          <div className="row">
            <span className="pill add">+{changes.filter((c) => c.op === "create").length}</span>
            <span className="pill indigo">~{changes.filter((c) => c.op === "update").length}</span>
            <span className="pill del">−{changes.filter((c) => c.op === "delete").length}</span>
            <span className="faint">{t("changes")}</span>
          </div>
          <label className="field">
            <span>{t("Summary")}</span>
            <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t("e.g. Fix reading of 三日")} />
          </label>
          <label className="field">
            <span>{t("Note for the reviewer (optional)")}</span>
            <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          {!user && (
            <label className="field">
              <span>{t("Your name (optional)")}</span>
              <input className="input" value={guestName} onChange={(e) => setGuest(e.target.value)} />
              <span className="hint">{t("You are not signed in. A reviewer will check your proposal before it is used.")}</span>
            </label>
          )}
          {isReviewer && (
            <label className="check">
              <input type="checkbox" checked={mergeNow} onChange={(e) => setMergeNow(e.target.checked)} />
              <span>
                {t("Merge right away")}
                <div className="faint">{t("Open the proposal and merge it right away")}</div>
              </span>
            </label>
          )}
          <ErrorBox error={submit.error} />
          <div className="row">
            <button className="btn primary" disabled={!changes.length || !validChar || submit.isPending} onClick={() => submit.mutate(isReviewer && mergeNow)}>
              {isReviewer && mergeNow ? t("Propose and merge") : t("Propose changes")}
            </button>
            <button className="btn ghost" onClick={onCancel}>
              {t("Cancel")}
            </button>
          </div>
        </section>
      </aside>
    </div>
  );
}
