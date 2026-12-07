// Client twin of kanjibase/domain/diff.py `diff` for previews that come back
// as before/after documents (import preview).
import type { FieldChange } from "../api/types";

const eq = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
const isScalarList = (v: unknown) => Array.isArray(v) && v.every((x) => typeof x !== "object" || x === null);
// Lists of small objects still shown as added / removed items (see ITEM_LISTS in diff.py).
const ITEM_LISTS = ["onyomi", "kunyomi"];
// Readings stored before they had an importance are plain strings.
const readings = (v: unknown) => (Array.isArray(v) ? v.map((x) => (typeof x === "string" ? { text: x, significance: 0 } : x)) : v);

export function docDiff(before: Record<string, unknown> | null, after: Record<string, unknown> | null): FieldChange[] {
  const b = before ?? {};
  const a = after ?? {};
  const out: FieldChange[] = [];
  for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
    const items = ITEM_LISTS.includes(key);
    const old = items ? readings(b[key]) : b[key];
    const nu = items ? readings(a[key]) : a[key];
    if (eq(old, nu)) continue;
    if ((isObj(old) || old == null) && (isObj(nu) || nu == null) && (isObj(old) || isObj(nu))) {
      const o = (old ?? {}) as Record<string, unknown>;
      const n = (nu ?? {}) as Record<string, unknown>;
      for (const sub of new Set([...Object.keys(o), ...Object.keys(n)])) {
        if (!eq(o[sub], n[sub])) out.push({ field: `${key}.${sub}`, before: o[sub] ?? null, after: n[sub] ?? null });
      }
      continue;
    }
    const listLike = (v: unknown) => v == null || (Array.isArray(v) && (items || isScalarList(v)));
    if (listLike(old) && listLike(nu) && (Array.isArray(old) || Array.isArray(nu))) {
      const o = (old ?? []) as unknown[];
      const n = (nu ?? []) as unknown[];
      const has = (list: unknown[], x: unknown) => list.some((y) => eq(x, y));
      out.push({ field: key, before: old, after: nu, added: n.filter((x) => !has(o, x)), removed: o.filter((x) => !has(n, x)) });
      continue;
    }
    out.push({ field: key, before: old ?? null, after: nu ?? null });
  }
  return out;
}

/** Value at a conflict path: a top-level field, or `field.key` inside a dict field (`meaning.cs`). */
export function fieldAt(doc: Record<string, unknown>, path: string): unknown {
  const [field, key] = splitPath(path);
  const value = doc[field];
  if (key === undefined) return value;
  return value && typeof value === "object" ? (value as Record<string, unknown>)[key] : undefined;
}

/** `doc` with the value at `path` replaced; `undefined` removes a dict key. */
export function withFieldAt(doc: Record<string, unknown>, path: string, value: unknown): Record<string, unknown> {
  const [field, key] = splitPath(path);
  if (key === undefined) return { ...doc, [field]: value };
  const inner = { ...((doc[field] as Record<string, unknown> | undefined) ?? {}) };
  if (value === undefined) delete inner[key];
  else inner[key] = value;
  return { ...doc, [field]: inner };
}

/** Does a diff row of `field` fall under one of the conflict paths? */
export function inConflict(field: string, conflicts: string[]): boolean {
  return conflicts.some((c) => c === field || field.startsWith(`${c}.`));
}

function splitPath(path: string): [string, string | undefined] {
  const dot = path.indexOf(".");
  return dot < 0 ? [path, undefined] : [path.slice(0, dot), path.slice(dot + 1)];
}
