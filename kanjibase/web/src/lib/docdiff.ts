// Client twin of kanjibase/domain/diff.py `diff` for previews that come back
// as before/after documents (import preview).
import type { FieldChange } from "../api/types";

const eq = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
const isScalarList = (v: unknown) => Array.isArray(v) && v.every((x) => typeof x !== "object" || x === null);

export function docDiff(before: Record<string, unknown> | null, after: Record<string, unknown> | null): FieldChange[] {
  const b = before ?? {};
  const a = after ?? {};
  const out: FieldChange[] = [];
  for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
    const old = b[key];
    const nu = a[key];
    if (eq(old, nu)) continue;
    if ((isObj(old) || old == null) && (isObj(nu) || nu == null) && (isObj(old) || isObj(nu))) {
      const o = (old ?? {}) as Record<string, unknown>;
      const n = (nu ?? {}) as Record<string, unknown>;
      for (const sub of new Set([...Object.keys(o), ...Object.keys(n)])) {
        if (!eq(o[sub], n[sub])) out.push({ field: `${key}.${sub}`, before: o[sub] ?? null, after: n[sub] ?? null });
      }
      continue;
    }
    if ((isScalarList(old) || old == null) && (isScalarList(nu) || nu == null) && (Array.isArray(old) || Array.isArray(nu))) {
      const o = (old ?? []) as unknown[];
      const n = (nu ?? []) as unknown[];
      out.push({ field: key, before: old, after: nu, added: n.filter((x) => !o.includes(x)), removed: o.filter((x) => !n.includes(x)) });
      continue;
    }
    out.push({ field: key, before: old ?? null, after: nu ?? null });
  }
  return out;
}
