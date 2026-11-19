import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { parse } from "../lib/furigana";
import { diffChars } from "../lib/textdiff";
import { useT } from "../i18n";
import type { Note, ProposalAuthor, Severity, SeverityCount } from "../api/types";

/** A kanji in its manuscript square. */
export function Cell({ char, size = "", title }: { char: string; size?: "" | "xl" | "l" | "s" | "xs"; title?: string }) {
  return (
    <span className={`cell ${size}`} title={title} lang="ja">
      <span>{char}</span>
    </span>
  );
}

/** Word with furigana markup rendered as ruby. Broken markup shows as typed. */
export function Ruby({ text, hidden = false }: { text: string; hidden?: boolean }) {
  const parsed = parse(text);
  if (parsed.errors.length) return <span lang="ja">{text}</span>;
  return (
    <span lang="ja" className="jp">
      {parsed.segments.map((s, i) =>
        s.ruby ? (
          <ruby key={i}>
            {s.base}
            <rt style={hidden ? { visibility: "hidden" } : undefined}>{s.ruby}</rt>
          </ruby>
        ) : (
          <span key={i}>{s.base}</span>
        ),
      )}
    </span>
  );
}

/** Free text with furigana markup (notes): ruby line by line, so one broken
 * line does not spoil the rest. */
export function RubyText({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <>
      {lines.map((line, i) => (
        <span key={i}>
          <Ruby text={line} />
          {i < lines.length - 1 && "\n"}
        </span>
      ))}
    </>
  );
}

/** Notes as read-only text: heading in bold, minor ones greyed out. */
export function NoteList({ notes, className }: { notes: Note[] | undefined; className?: string }) {
  if (!notes?.length) return null;
  return (
    <div className={`note-list${className ? ` ${className}` : ""}`}>
      {notes.map((n, i) => (
        <p key={i} className={n.significance ? "minor" : undefined}>
          {n.label && (
            <b>
              <Ruby text={n.label} />:{" "}
            </b>
          )}
          <RubyText text={n.text} />
        </p>
      ))}
    </div>
  );
}

/** Word property (godan, fukisokuna…): its name, the explanation on hover —
 * the same title / detail pair the generated decks show. */
export function LabelChip({ label }: { label: string }) {
  const t = useT();
  const detail = t(`${label}.detail`);
  return (
    <span className={`label-chip ${label}`} title={detail === `${label}.detail` ? undefined : detail}>
      {t(label)}
    </span>
  );
}

export function Reading({ value }: { value: string }) {
  const [stem, okuri] = value.split("・");
  return (
    <span>
      {stem}
      {okuri !== undefined && <span className="okuri">・{okuri}</span>}
    </span>
  );
}

/** Inline character diff of two strings. */
export function InlineDiff({ before, after }: { before: string; after: string }) {
  return (
    <span>
      {diffChars(before, after).map((p, i) =>
        p.kind === "same" ? (
          <span key={i}>{p.text}</span>
        ) : p.kind === "add" ? (
          <ins key={i} className="d">
            {p.text}
          </ins>
        ) : (
          <del key={i} className="d">
            {p.text}
          </del>
        ),
      )}
    </span>
  );
}

export function SeverityPills({ counts, zero = false }: { counts: Partial<SeverityCount>; zero?: boolean }) {
  const t = useT();
  const order: Severity[] = ["error", "warning", "info"];
  const shown = order.filter((s) => zero || (counts[s] ?? 0) > 0);
  if (!shown.length) return <span className="pill add">{t("No issues")}</span>;
  return (
    <span className="row" style={{ gap: 4 }}>
      {shown.map((s) => (
        <span key={s} className={`pill ${s}`} title={t(s)}>
          <span className={`dot ${s}`} /> {counts[s] ?? 0}
        </span>
      ))}
    </span>
  );
}

function hue(seed: string): number {
  let h = 0;
  for (const c of seed) h = (h * 31 + c.charCodeAt(0)) % 360;
  return h;
}

/** Who proposed something. Anonymous browsers get a dashed avatar in a colour
 * derived from their fingerprint, so one person's proposals are recognisable. */
export function Who({ author, compact = false }: { author: ProposalAuthor; compact?: boolean }) {
  const t = useT();
  const seed = author.user_id ?? author.client ?? author.name;
  const color = `hsl(${hue(seed)} 45% 42%)`;
  const initial = (author.name || "?").slice(0, 1).toUpperCase();
  return (
    <span className="who" title={author.anonymous ? t("Not signed in · browser {id}", { id: author.client ?? "?" }) : author.username ?? ""}>
      <span className={`av ${author.anonymous ? "anon" : ""}`} style={author.anonymous ? { color } : { background: color }}>
        {initial}
      </span>
      {!compact && (
        <span>
          {author.name}
          {author.anonymous ? (
            <span className="faint"> · {t("guest")}</span>
          ) : author.role && author.role !== "contributor" ? (
            <span className="faint"> · {t(author.role)}</span>
          ) : null}
        </span>
      )}
    </span>
  );
}

export function Loading() {
  const t = useT();
  return <div className="empty">{t("Loading…")}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return <div className="error-box">{error instanceof Error ? error.message : String(error)}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function timeAgo(iso: string, lang: string): string {
  const seconds = (Date.now() - new Date(iso).getTime()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  const steps: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, "second"],
    [60, "minute"],
    [24, "hour"],
    [30, "day"],
    [12, "month"],
    [Infinity, "year"],
  ];
  let value = seconds;
  for (const [size, unit] of steps) {
    if (Math.abs(value) < size) return rtf.format(-Math.round(value), unit);
    value /= size;
  }
  return "";
}

// --- toast -------------------------------------------------------------------
const ToastCtx = createContext<(message: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    if (!message) return;
    const id = setTimeout(() => setMessage(null), 3500);
    return () => clearTimeout(id);
  }, [message]);
  const show = useCallback((m: string) => setMessage(m), []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {message && (
        <div className="toast" role="status">
          {message}
        </div>
      )}
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

export function Tabs<K extends string>({ tabs, value, onChange }: { tabs: [K, ReactNode][]; value: K; onChange: (k: K) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map(([key, label]) => (
        <button key={key} role="tab" aria-selected={value === key} onClick={() => onChange(key)}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function Segmented<K extends string | number>({
  options,
  value,
  onChange,
  label,
}: {
  options: [K, ReactNode][];
  value: K;
  onChange: (k: K) => void;
  label: string;
}) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={String(key)} type="button" aria-pressed={value === key} onClick={() => onChange(key)}>
          {text}
        </button>
      ))}
    </div>
  );
}
