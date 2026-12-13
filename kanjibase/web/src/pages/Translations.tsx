import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, getGuestName, post, query, setGuestName } from "../api/client";
import type { CollectionData, ContentType, Coverage, Entity, EntryText, GapStatus, Page, ProposalSummary, TranslationDoc } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { languageName, useContentLanguages } from "../lib/languages";
import { readingList } from "../lib/readings";
import { emptyTranslation, exampleTexts, lessonNames, plannedChange, type PlannedText } from "../lib/translations";
import { Cell, Empty, ErrorBox, Loading, Ruby, RubyText, useToast } from "../components/ui";

const PAGE = 20;
const STATUSES: GapStatus[] = ["incomplete", "missing", "outdated", "all"];
const TYPES: ContentType[] = ["kanji", "vocab", "collection", "asset"];

/**
 * Fill in texts per language: pick the language to write in and one to read
 * from, then type the missing ones. Everything typed goes out as one proposal;
 * no account needed.
 */
export function TranslationsPage() {
  const { t, lang: ui } = useI18n();
  const { user } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { languages, primary } = useContentLanguages();
  const [params, setParams] = useSearchParams();
  const target = params.get("lang") ?? languages.find((l) => l !== primary) ?? primary ?? "";
  const source = params.get("from") ?? (target === primary ? languages.find((l) => l !== primary) : primary) ?? "";
  const status = (params.get("status") ?? "incomplete") as GapStatus;
  const type = params.get("type") ?? "";
  const collection = params.get("collection") ?? "";
  const q = params.get("q") ?? "";
  const offset = Number(params.get("offset") ?? 0);
  const set = (changes: Record<string, string | number>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value === "" || value === 0) next.delete(key);
      else next.set(key, String(value));
    }
    if (!("offset" in changes)) next.delete("offset");
    setParams(next, { replace: true });
  };

  const [drafts, setDrafts] = useState<Record<string, TranslationDoc>>({});
  const [confirmed, setConfirmed] = useState<Set<string>>(new Set());
  const [guestName, setGuest] = useState(getGuestName());
  // Drafts belong to one language.
  useEffect(() => {
    setDrafts({});
    setConfirmed(new Set());
  }, [target]);

  const collections = useQuery({
    queryKey: ["entities", "collection", "all"],
    queryFn: () => get<Page<Entity<CollectionData>>>(`/entities${query({ type: "collection", limit: 1000 })}`),
    staleTime: 60_000,
  });
  const coverage = useQuery({
    queryKey: ["translations", "coverage", collection],
    queryFn: () => get<Coverage>(`/translations/coverage${query({ collection })}`),
  });
  const gaps = useQuery({
    queryKey: ["translations", "gaps", target, status, type, collection, q, offset],
    queryFn: () =>
      get<Page<EntryText>>(`/translations/gaps${query({ lang: target, status, type, collection, q, offset, limit: PAGE })}`),
    enabled: !!target,
  });

  const items = gaps.data?.items ?? [];
  const known = useMemo(() => new Map(items.map((e) => [e.id, e])), [items]);
  // Entries edited on earlier pages stay in the proposal.
  const [seen, setSeen] = useState<Map<string, EntryText>>(new Map());
  useEffect(() => {
    if (items.length) setSeen((s) => new Map([...s, ...known]));
  }, [items, known]);

  const planned: PlannedText[] = Object.entries(drafts)
    .map(([id, doc]) => {
      const entry = seen.get(id) ?? known.get(id);
      return entry ? plannedChange(entry, target, doc, confirmed.has(id)) : null;
    })
    .filter((c): c is PlannedText => !!c);
  for (const id of confirmed) {
    const entry = seen.get(id) ?? known.get(id);
    if (entry && !drafts[id] && entry.translations[target]?.data) {
      const change = plannedChange(entry, target, entry.translations[target].data!, true);
      if (change) planned.push(change);
    }
  }

  const submit = useMutation({
    mutationFn: () =>
      post<ProposalSummary>("/proposals", {
        title: t("{language} texts for {n} entries", { language: languageName(target, ui), n: planned.length }),
        changes: planned,
      }),
    onSuccess: (p) => {
      toast(t("Thank you! Proposal #{id} is waiting for review.", { id: p.id }));
      setDrafts({});
      setConfirmed(new Set());
      qc.invalidateQueries({ queryKey: ["proposals"] });
      navigate(`/proposals/${p.id}`);
    },
  });

  if (!languages.length) return <Loading />;
  const name = (code: string) => languageName(code, ui);
  const total = gaps.data?.total ?? 0;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Translations")}</h1>
          <p className="lede">
            {t("Every entry exists in a language only once its text is written in it. Find what is missing or out of date, type it in, and send it all as one proposal — no account needed.")}
          </p>
        </div>
      </div>

      <section className="panel stack" aria-label={t("Coverage")}>
        <div className="row">
          <b style={{ flex: 1 }}>{t("Coverage")}</b>
          <select className="select" style={{ width: "auto" }} value={collection} onChange={(e) => set({ collection: e.target.value })} aria-label={t("Ordering")}>
            <option value="">{t("All entries")}</option>
            {collections.data?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.data.name}
              </option>
            ))}
          </select>
        </div>
        <ErrorBox error={coverage.error} />
        {coverage.data && (
          <div className="bars">
            {coverage.data.languages.map((code) => {
              const c = coverage.data!.overall[code];
              return (
                <div key={code} className="bar">
                  <button onClick={() => set({ lang: code, from: code === source ? "" : source })} aria-pressed={code === target}>
                    <span className="label" style={{ fontWeight: code === target ? 700 : 400 }}>
                      {name(code)} <span className="faint">· {t("{n} of {total} kanji and words", { n: c.exists, total: coverage.data!.total })}</span>
                      {c.outdated > 0 && <span className="pill warning" style={{ marginLeft: 6 }}>{t("{n} outdated", { n: c.outdated })}</span>}
                    </span>
                    <div className="track">
                      <div className="fill" style={{ width: `${c.percent}%`, background: c.percent >= 100 ? "var(--add)" : "var(--indigo)" }} />
                    </div>
                  </button>
                  <span className="faint" style={{ textAlign: "right" }}>
                    {c.percent}%
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <div className="panel row" style={{ marginTop: 14 }}>
        <label className="row">
          <span>{t("Write in")}</span>
          <select className="select" style={{ width: "auto" }} value={target} onChange={(e) => set({ lang: e.target.value })}>
            {languages.map((code) => (
              <option key={code} value={code}>
                {name(code)}
              </option>
            ))}
          </select>
        </label>
        <label className="row">
          <span>{t("Read from")}</span>
          <select className="select" style={{ width: "auto" }} value={source} onChange={(e) => set({ from: e.target.value })}>
            {languages
              .filter((code) => code !== target)
              .map((code) => (
                <option key={code} value={code}>
                  {name(code)}
                </option>
              ))}
          </select>
        </label>
        <select className="select" style={{ width: "auto" }} value={status} onChange={(e) => set({ status: e.target.value === "incomplete" ? "" : e.target.value })} aria-label={t("Show")}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`gaps.${s}`)}
            </option>
          ))}
        </select>
        <select className="select" style={{ width: "auto" }} value={type} onChange={(e) => set({ type: e.target.value })} aria-label={t("Type")}>
          <option value="">{t("All types")}</option>
          {TYPES.map((k) => (
            <option key={k} value={k}>
              {t(k)}
            </option>
          ))}
        </select>
        <input className="input" style={{ width: 160 }} placeholder={t("Search")} defaultValue={q} onKeyDown={(e) => e.key === "Enter" && set({ q: e.currentTarget.value })} aria-label={t("Search")} />
      </div>

      <ErrorBox error={gaps.error} />
      {gaps.isLoading ? (
        <Loading />
      ) : !items.length ? (
        <Empty>{status === "incomplete" ? t("Nothing left to translate here.") : t("Nothing matches.")}</Empty>
      ) : (
        <div className="stack" style={{ marginTop: 14 }}>
          <span className="faint">{t("{n} entries", { n: total })}</span>
          {items.map((entry) => (
            <EntryCard
              key={entry.id}
              entry={entry}
              source={source}
              target={target}
              draft={drafts[entry.id]}
              onDraft={(doc) => setDrafts((d) => ({ ...d, [entry.id]: doc }))}
              confirmed={confirmed.has(entry.id)}
              onConfirm={(on) =>
                setConfirmed((s) => {
                  const next = new Set(s);
                  if (on) next.add(entry.id);
                  else next.delete(entry.id);
                  return next;
                })
              }
            />
          ))}
          <div className="row">
            <button className="btn" disabled={offset === 0} onClick={() => set({ offset: Math.max(0, offset - PAGE) })}>
              {t("Previous")}
            </button>
            <span className="faint">
              {offset + 1}–{Math.min(offset + PAGE, total)} / {total}
            </span>
            <button className="btn" disabled={offset + PAGE >= total} onClick={() => set({ offset: offset + PAGE })}>
              {t("Next")}
            </button>
          </div>
        </div>
      )}

      <div className="panel row submit-bar" style={{ position: "sticky", bottom: 0, marginTop: 14 }}>
        <span style={{ flex: 1 }}>
          {planned.length ? <b>{t("{n} texts ready to send", { n: planned.length })}</b> : <span className="faint">{t("Type a text to start.")}</span>}
          {!user && (
            <span className="faint">
              {" · "}
              {t("No account needed.")} <Link to={`/login?next=${encodeURIComponent("/translations")}`}>{t("Sign in")}</Link>{" "}
              {t("to keep track of your contributions.")}
            </span>
          )}
        </span>
        {!user && (
          <input className="input" style={{ width: 180 }} placeholder={t("Your name (optional)")} value={guestName} onChange={(e) => setGuest(e.target.value)} aria-label={t("Your name (optional)")} />
        )}
        <button
          className="btn primary"
          disabled={!planned.length || submit.isPending}
          onClick={() => {
            if (!user) setGuestName(guestName);
            submit.mutate();
          }}
        >
          {t("Send for review")}
        </button>
      </div>
      <ErrorBox error={submit.error} />
    </>
  );
}

function EntryCard({
  entry,
  source,
  target,
  draft,
  onDraft,
  confirmed,
  onConfirm,
}: {
  entry: EntryText;
  source: string;
  target: string;
  draft: TranslationDoc | undefined;
  onDraft: (doc: TranslationDoc) => void;
  confirmed: boolean;
  onConfirm: (on: boolean) => void;
}) {
  const { t, lang: ui } = useI18n();
  const mine = entry.translations[target];
  const theirs = entry.translations[source]?.data ?? null;
  const doc = draft ?? mine?.data ?? emptyTranslation(entry, target);
  const edit = (change: Partial<TranslationDoc>) => onDraft({ ...doc, ...change });
  const base = entry.entry;

  const rows: ReactNode[] = [];
  const row = (id: string, label: ReactNode, from: string, input: ReactNode, missing: boolean) =>
    rows.push(
      <div key={id} className="translation-row">
        <div className="translation-label">{label}</div>
        <div className={`translation-source ${from ? "" : "faint"}`}>{from || "—"}</div>
        <div className={missing ? "translation-missing" : undefined}>{input}</div>
      </div>,
    );
  const isMissing = (part: string) => !!mine?.missing.includes(part);
  const text = (value: string, onChange: (v: string) => void, label: string, multiline = false) =>
    multiline ? (
      <textarea className="textarea" style={{ minHeight: 60 }} value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} />
    ) : (
      <input className="input" value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} />
    );

  if (entry.type === "kanji" || entry.type === "vocab") {
    row("meaning", t("Meaning"), theirs?.meaning ?? "", text(doc.meaning, (v) => edit({ meaning: v }), t("Meaning")), isMissing("meaning"));
  }
  if (entry.type === "vocab") {
    const sentences = (base.examples as { text: string }[] | undefined) ?? [];
    const from = exampleTexts(entry, theirs);
    const mineTexts = exampleTexts(entry, doc);
    sentences.forEach((example, i) =>
      row(
        `example-${i}`,
        <RubyText text={example.text} />,
        from[i],
        text(
          mineTexts[i],
          (v) => {
            const next = [...mineTexts];
            next[i] = v;
            edit({ examples: sentences.map((s, j) => ({ text: s.text, translation: next[j] })) });
          },
          t("Translation of the example"),
        ),
        isMissing(`examples.${i}`),
      ),
    );
  }
  if (entry.type === "kanji" || entry.type === "vocab") {
    const count = ((base.notes as unknown[] | undefined) ?? []).length;
    for (let i = 0; i < count; i++) {
      const theirsNote = theirs?.notes[i];
      const note = doc.notes[i] ?? { label: "", text: "" };
      const setNote = (change: Partial<typeof note>) => {
        const notes = Array.from({ length: count }, (_, j) => doc.notes[j] ?? { label: "", text: "" });
        notes[i] = { ...note, ...change };
        edit({ notes });
      };
      row(
        `note-${i}`,
        t("Note {n}", { n: i + 1 }),
        theirsNote ? [theirsNote.label, theirsNote.text].filter(Boolean).join(": ") : "",
        <div className="stack" style={{ gap: 4 }}>
          {text(note.label, (v) => setNote({ label: v }), t("Note heading"))}
          {text(note.text, (v) => setNote({ text: v }), t("Note"), true)}
        </div>,
        isMissing(`notes.${i}`),
      );
    }
  }
  if (entry.type === "collection") {
    row("name", t("Name"), theirs?.name ?? "", text(doc.name, (v) => edit({ name: v }), t("Name")), isMissing("name"));
    row("description", t("Description"), theirs?.description ?? "", text(doc.description, (v) => edit({ description: v }), t("Description"), true), isMissing("description"));
    const lessons = (base.lessons as { key: string }[] | undefined) ?? [];
    const from = lessonNames(entry, theirs);
    const names = lessonNames(entry, doc);
    lessons.forEach((lesson, i) =>
      row(
        `lesson-${i}`,
        t("Lesson {key}", { key: lesson.key }),
        from[i],
        text(
          names[i],
          (v) => {
            const next = [...names];
            next[i] = v;
            edit({ lessons: lessons.map((l, j) => ({ key: l.key, name: next[j] })) });
          },
          t("Lesson name"),
        ),
        isMissing(`lessons.${lesson.key}`),
      ),
    );
  }
  if (entry.type === "asset") {
    row("title", t("Title"), theirs?.title ?? "", text(doc.title, (v) => edit({ title: v }), t("Title")), isMissing("title"));
    row("description", t("Description"), theirs?.description ?? "", text(doc.description, (v) => edit({ description: v }), t("Description"), true), isMissing("description"));
    row("attribution", t("Attribution"), theirs?.attribution ?? "", text(doc.attribution, (v) => edit({ attribution: v }), t("Attribution")), isMissing("attribution"));
  }

  const leftovers = (mine?.orphans ?? []).filter((o) => o.startsWith("examples:"));
  return (
    <div className="panel stack translation-card" style={{ gap: 8 }}>
      <div className="row">
        <EntryHead entry={entry} />
        <span style={{ flex: 1 }} />
        {!mine?.exists && <span className="pill info">{t("not in {language} yet", { language: languageName(target, ui) })}</span>}
        {mine?.exists && mine.missing.length > 0 && <span className="pill">{t("{n} texts missing", { n: mine.missing.length })}</span>}
        {mine?.outdated && (
          <span className="pill warning" title={t("The entry changed after this text was written. Check it still fits.")}>
            {t("outdated")}
          </span>
        )}
      </div>
      <div className="translation-grid">
        <div className="translation-row faint">
          <div />
          <div>{languageName(source, ui)}</div>
          <div>{languageName(target, ui)}</div>
        </div>
        {rows}
      </div>
      {leftovers.length > 0 && (
        <div className="faint">
          {t("Earlier texts of sentences the entry no longer has:")}{" "}
          {(mine?.data?.examples ?? [])
            .filter((e) => leftovers.includes(`examples:${e.text}`))
            .map((e) => `${e.text} → ${e.translation}`)
            .join(" · ")}
        </div>
      )}
      {mine?.outdated && !draft && (
        <label className="row">
          <input type="checkbox" checked={confirmed} onChange={(e) => onConfirm(e.target.checked)} />
          <span>{t("Still correct as it is")}</span>
        </label>
      )}
    </div>
  );
}

function EntryHead({ entry }: { entry: EntryText }) {
  const { t } = useI18n();
  const base = entry.entry;
  if (entry.type === "kanji") {
    const readings = [...readingList(base.onyomi), ...readingList(base.kunyomi)].map((r) => r.text).join("、");
    return (
      <Link to={`/kanji/${encodeURIComponent(entry.key)}`} className="row">
        <Cell char={entry.key} size="s" /> <span className="jp faint">{readings}</span>
      </Link>
    );
  }
  if (entry.type === "vocab") {
    return (
      <Link to={`/entity/${entry.id}`} className="row">
        <span className="pill">{t("vocab")}</span> <Ruby text={String(base.tango ?? entry.key)} />
      </Link>
    );
  }
  if (entry.type === "collection") {
    return (
      <Link to={`/orderings/${entry.id}`} className="row">
        <span className="pill">{t("collection")}</span> <b>{entry.key}</b>
      </Link>
    );
  }
  return (
    <span className="row">
      <span className="pill">{t("asset")}</span> <b>{entry.key}</b>
    </span>
  );
}
