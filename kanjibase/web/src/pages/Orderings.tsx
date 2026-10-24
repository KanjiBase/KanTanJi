import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { get, post, query } from "../api/client";
import type { CollectionData, Entity, Lesson, Page, ProposalSummary } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { Cell, Empty, ErrorBox, Loading, useToast } from "../components/ui";

export function OrderingsPage() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const collections = useQuery({
    queryKey: ["entities", "collection"],
    queryFn: () => get<Page<Entity<CollectionData>>>(`/entities${query({ type: "collection", limit: 1000 })}`),
  });
  if (collections.isLoading) return <Loading />;
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Orderings")}</h1>
          <p className="lede">{t("An ordering arranges kanji into sections — by textbook, JLPT level or school year. Words are graded by it: what you can learn now, and what comes later.")}</p>
        </div>
        <button className="btn primary" onClick={() => navigate("/orderings/new")}>
          {t("New ordering")}
        </button>
      </div>
      <ErrorBox error={collections.error} />
      {!collections.data?.items.length && <Empty>{t("No orderings yet.")}</Empty>}
      <div className="cards">
        {collections.data?.items.map((c) => {
          const kanji = c.data.lessons.flatMap((l) => l.kanji);
          return (
            <Link key={c.id} to={`/orderings/${c.id}`} className="panel" style={{ textDecoration: "none", color: "inherit" }}>
              <b>{c.data.name}</b>
              {!c.data.published && <span className="pill" style={{ marginLeft: 6 }}>{t("not published")}</span>}
              <div className="faint">{t("{n} kanji in {m} sections", { n: new Set(kanji).size, m: c.data.lessons.length })}</div>
              <div className="lesson-strip">
                {kanji.slice(0, 18).map((k, i) => (
                  <Cell key={i} char={k} size="xs" />
                ))}
              </div>
            </Link>
          );
        })}
      </div>
    </>
  );
}

const blank: CollectionData = { name: "", description: "", legacy_id: null, lessons: [], published: true };

const newSection = (t: (s: string, v?: Record<string, number>) => string, count: number): Lesson => ({
  key: String(Date.now()),
  name: t("Section {n}", { n: count + 1 }),
  order: count + 1,
  kanji: [],
  hidden: false,
});

export function OrderingPage() {
  const { id = "" } = useParams();
  const isNew = id === "new";
  const { t } = useI18n();
  const { isReviewer } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const entity = useQuery({ queryKey: ["entity", id], queryFn: () => get<Entity<CollectionData>>(`/entities/${id}`), enabled: !isNew });
  // A new ordering opens in edit mode with one empty section to type kanji into.
  const [draft, setDraft] = useState<CollectionData | null>(isNew ? { ...structuredClone(blank), lessons: [newSection(t, 0)] } : null);
  const [title, setTitle] = useState("");

  const original = entity.data?.data;
  const doc = draft ?? original;
  const changed = draft && JSON.stringify(draft) !== JSON.stringify(original);

  const propose = useMutation({
    mutationFn: async (merge: boolean) => {
      const ordered = { ...draft!, lessons: draft!.lessons.map((l, i) => ({ ...l, order: i + 1 })) };
      const p = await post<ProposalSummary>("/proposals", {
        title,
        changes: [{ op: isNew ? "create" : "update", entity_type: "collection", entity_id: isNew ? null : id, data: ordered }],
      });
      if (merge) await post(`/proposals/${p.id}/merge`, {});
      return { p, merge };
    },
    onSuccess: ({ p, merge }) => {
      toast(merge ? t("Merged.") : t("Proposal #{id} opened. A reviewer will look at it.", { id: p.id }));
      navigate(merge && !isNew ? `/orderings/${id}` : `/proposals/${p.id}`);
      setDraft(null);
    },
  });

  if (!isNew && entity.isLoading) return <Loading />;
  if (!doc) return <ErrorBox error={entity.error} />;
  const editing = !!draft;
  const setLesson = (i: number, patch: Partial<Lesson>) => setDraft({ ...draft!, lessons: draft!.lessons.map((l, j) => (j === i ? { ...l, ...patch } : l)) });
  const move = (i: number, d: number) => {
    const lessons = [...draft!.lessons];
    const [l] = lessons.splice(i, 1);
    lessons.splice(i + d, 0, l);
    setDraft({ ...draft!, lessons });
  };
  const lessons = editing ? doc.lessons : [...doc.lessons].sort((a, b) => a.order - b.order);

  return (
    <>
      <Link to="/orderings" className="faint">
        ← {t("Orderings")}
      </Link>
      <div className="page-head">
        {editing ? (
          <div className="stack" style={{ flex: 1 }}>
            {isNew && <h1>{t("New ordering")}</h1>}
            <input className="input" style={{ fontSize: 24 }} value={doc.name} onChange={(e) => setDraft({ ...draft!, name: e.target.value })} placeholder={t("Ordering name")} aria-label={t("Ordering name")} />
            <textarea className="textarea" value={doc.description} onChange={(e) => setDraft({ ...draft!, description: e.target.value })} placeholder={t("Description")} />
            <label className="check">
              <input type="checkbox" checked={doc.published} onChange={(e) => setDraft({ ...draft!, published: e.target.checked })} />
              {t("Published in Downloads")}
            </label>
          </div>
        ) : (
          <div>
            <h1>{doc.name}</h1>
            <p className="lede">{doc.description}</p>
          </div>
        )}
        {!editing && (
          <div className="row">
            <Link className="btn" to={`/build?ordering=${id}`}>
              {t("Build a pack")}
            </Link>
            <button className="btn primary" onClick={() => setDraft(structuredClone(original!))}>
              {t("Edit")}
            </button>
          </div>
        )}
      </div>

      <div className="stack">
        {lessons.map((l, i) => (
          <section key={editing ? i : l.key} className="panel">
            {editing ? (
              <div className="stack">
                <div className="row">
                  <input className="input" style={{ flex: 1, width: "auto" }} value={l.name} onChange={(e) => setLesson(i, { name: e.target.value })} aria-label={t("Section name")} />
                  <label className="check">
                    <input type="checkbox" checked={l.hidden} onChange={(e) => setLesson(i, { hidden: e.target.checked })} />
                    {t("Hidden")}
                  </label>
                  <button className="btn small ghost" disabled={i === 0} onClick={() => move(i, -1)} aria-label={t("Move up")}>
                    ↑
                  </button>
                  <button className="btn small ghost" disabled={i === lessons.length - 1} onClick={() => move(i, 1)} aria-label={t("Move down")}>
                    ↓
                  </button>
                  <button className="btn small ghost danger" onClick={() => setDraft({ ...draft!, lessons: draft!.lessons.filter((_, j) => j !== i) })}>
                    {t("Remove")}
                  </button>
                </div>
                <input
                  className="input jp"
                  style={{ fontSize: 22 }}
                  value={l.kanji.join("")}
                  onChange={(e) => setLesson(i, { kanji: Array.from(e.target.value).filter((c) => c.trim() && c !== "," && c !== "、") })}
                  aria-label={t("Kanji in this section")}
                />
              </div>
            ) : (
              <>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <b>
                    {l.name} {l.hidden && <span className="pill">{t("hidden")}</span>}
                  </b>
                  <span className="faint">{t("{n} kanji", { n: l.kanji.length })}</span>
                </div>
                <div className="lesson-strip">
                  {l.kanji.map((k, j) => (
                    <Link key={j} to={`/kanji/${encodeURIComponent(k)}`} style={{ textDecoration: "none" }}>
                      <Cell char={k} size="s" />
                    </Link>
                  ))}
                </div>
              </>
            )}
          </section>
        ))}
        {!lessons.length && <Empty>{t("No sections yet.")}</Empty>}
        {editing && (
          <button className="btn add-section" onClick={() => setDraft({ ...draft!, lessons: [...draft!.lessons, newSection(t, draft!.lessons.length)] })}>
            + {t("Add a section")}
          </button>
        )}
      </div>

      {editing && (
        <div className="bulk">
          <input className="input" style={{ flex: 1, minWidth: 160, background: "transparent", color: "inherit" }} placeholder={t("Summary of the change")} value={title} onChange={(e) => setTitle(e.target.value)} />
          <div className="row">
            <button className="btn primary" disabled={!changed || !doc.name || propose.isPending} onClick={() => propose.mutate(false)}>
              {t("Propose changes")}
            </button>
            {isReviewer && (
              <button className="btn" disabled={!changed || !doc.name || propose.isPending} onClick={() => propose.mutate(true)}>
                {t("Propose and merge")}
              </button>
            )}
            <button className="btn ghost" onClick={() => (isNew ? navigate("/orderings") : setDraft(null))}>
              {t("Cancel")}
            </button>
          </div>
        </div>
      )}
      <ErrorBox error={propose.error} />
    </>
  );
}
