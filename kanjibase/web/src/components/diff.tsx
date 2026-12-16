import type { FieldChange } from "../api/types";
import { useT } from "../i18n";
import { inConflict } from "../lib/docdiff";
import { importanceMark } from "../lib/readings";
import { InlineDiff, Ruby } from "./ui";

const FIELD_NAMES: Record<string, string> = {
  char: "Kanji",
  tango: "Word",
  onyomi: "On'yomi",
  kunyomi: "Kun'yomi",
  labels: "Labels",
  examples: "Examples",
  notes: "Notes",
  significance: "Importance",
  position: "Position",
  radical: "Radical",
  lessons: "Sections",
  name: "Name",
  description: "Description",
  published: "Published",
  license: "Licence",
  title: "Title",
  attribution: "Attribution",
  links: "Attached to",
  kanji: "Listed under",
  anchor: "Anchor kanji",
  anki_guid: "Anki ID",
};

export function fieldName(field: string, t: (s: string) => string): string {
  if (field.startsWith("meaning.")) return `${t("Meaning")} (${field.slice(8)})`;
  return t(FIELD_NAMES[field] ?? field);
}

/** One list item as people read it: a reading, a note, an example... */
export function describeItem(v: unknown): string {
  if (!v || typeof v !== "object") return String(v);
  const o = v as Record<string, unknown>;
  if ("text" in o && "translation" in o) return `${o.text}${o.translation ? ` — ${o.translation}` : ""}`;
  if ("label" in o && "text" in o) {
    const mark = importanceMark(o.significance as number | undefined);
    const md = o.format === "markdown" ? " [md]" : "";
    return `${o.label || "—"}${mark}${md}: ${o.text}`;
  }
  if ("text" in o && "significance" in o) return `${o.text}${importanceMark(o.significance as number)}`;
  if ("name" in o && "kanji" in o) return `${o.name}: ${(o.kanji as string[]).join("")}`;
  if ("entity_type" in o) return `${o.entity_type} (${o.role})`;
  return JSON.stringify(o);
}

export function describe(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return value.map(describeItem).join("\n");
  return JSON.stringify(value);
}

function Value({ field, value }: { field: string; value: unknown }) {
  if (field === "tango" && typeof value === "string") return <Ruby text={value} />;
  const text = describe(value);
  return <span style={{ whiteSpace: "pre-wrap" }}>{text}</span>;
}

/** What makes two list items "the same item": a reading by its text, a note by
 * its heading, an example by its sentence. Null when the item has no identity. */
function itemIdentity(v: unknown): string | null {
  if (typeof v === "string") return v;
  if (!v || typeof v !== "object") return null;
  const o = v as Record<string, unknown>;
  if ("label" in o) return o.label ? `label:${o.label}` : null;
  if ("text" in o) return `text:${o.text}`;
  if ("name" in o) return `name:${o.name}`;
  return null;
}

/** Removed and added items that are the same item edited (a reading whose
 * importance changed, a note whose text changed) are paired up. */
function pairItems(removed: unknown[], added: unknown[]) {
  const left = [...added];
  const changed: [unknown, unknown][] = [];
  const gone: unknown[] = [];
  for (const r of removed) {
    const id = itemIdentity(r);
    const j = id === null ? -1 : left.findIndex((a) => itemIdentity(a) === id);
    if (j < 0) gone.push(r);
    else changed.push([r, left.splice(j, 1)[0]]);
  }
  return { changed, gone, fresh: left };
}

/** One changed field, rendered for what it is: ruby for words, inline character
 * diff for text, added/removed chips for lists, before/after for the rest. */
export function FieldValueDiff({ change }: { change: FieldChange }) {
  const { field, before, after } = change;
  if (change.added !== undefined && Array.isArray(before ?? []) && Array.isArray(after ?? [])) {
    const key = (v: unknown) => JSON.stringify(v);
    const added = new Set((change.added ?? []).map(key));
    const kept = ((after as unknown[]) ?? []).filter((v) => !added.has(key(v)));
    const { changed, gone, fresh } = pairItems(change.removed ?? [], change.added ?? []);
    return (
      <span className="row" style={{ gap: 4 }}>
        {kept.map((v, i) => (
          <span key={`k${i}`} className="pill jp">
            {describeItem(v)}
          </span>
        ))}
        {changed.map(([b, a], i) => (
          <span key={`c${i}`} className="pill jp">
            <InlineDiff before={describeItem(b)} after={describeItem(a)} />
          </span>
        ))}
        {gone.map((v, i) => (
          <del key={`r${i}`} className="d jp">
            {describeItem(v)}
          </del>
        ))}
        {fresh.map((v, i) => (
          <ins key={`a${i}`} className="d jp">
            {describeItem(v)}
          </ins>
        ))}
      </span>
    );
  }
  if (field === "tango" && typeof before === "string" && typeof after === "string") {
    return (
      <div className="stack" style={{ gap: 4 }}>
        <div className="row" style={{ fontSize: 22 }}>
          <del className="d">
            <Ruby text={before} />
          </del>
          <ins className="d">
            <Ruby text={after} />
          </ins>
        </div>
        <span className="faint jp">
          <InlineDiff before={before} after={after} />
        </span>
      </div>
    );
  }
  if ((typeof before === "string" || before == null) && (typeof after === "string" || after == null) && (before || after)) {
    if (before && after) return <InlineDiff before={before} after={after} />;
    return before ? <del className="d">{before}</del> : <ins className="d">{after as string}</ins>;
  }
  return (
    <div className="side">
      <div className="before">
        <Value field={field} value={before} />
      </div>
      <div className="after">
        <Value field={field} value={after} />
      </div>
    </div>
  );
}

export function FieldDiffTable({ diff, conflicts = [] }: { diff: FieldChange[]; conflicts?: string[] }) {
  const t = useT();
  if (!diff.length) return <div className="faint" style={{ padding: "10px 14px" }}>{t("No field changes.")}</div>;
  return (
    <div className="fields">
      {diff.map((d) => {
        const conflict = inConflict(d.field, conflicts);
        return [
          <div key={`${d.field}-n`} className={`name ${conflict ? "conflict" : ""}`}>
            {fieldName(d.field, t)}
            {conflict && <div className="pill warning">{t("conflict")}</div>}
          </div>,
          <div key={`${d.field}-v`} className={conflict ? "conflict" : ""}>
            <FieldValueDiff change={d} />
          </div>,
        ];
      })}
    </div>
  );
}

/** Read-only rendering of a whole document (for creations and deletions). */
export function DocumentView({ data }: { data: Record<string, unknown> }) {
  const t = useT();
  const entries = Object.entries(data).flatMap(([k, v]) =>
    k === "meaning" && v && typeof v === "object"
      ? Object.entries(v as Record<string, string>).map(([lang, text]) => [`meaning.${lang}`, text] as const)
      : [[k, v] as const],
  );
  const shown = entries.filter(([k, v]) => k !== "anki_guid" && !(Array.isArray(v) && !v.length) && v !== null && v !== "");
  return (
    <div className="fields">
      {shown.map(([k, v]) => [
        <div key={`${k}-n`} className="name">
          {fieldName(k, t)}
        </div>,
        <div key={`${k}-v`}>
          <Value field={k} value={v} />
        </div>,
      ])}
    </div>
  );
}
