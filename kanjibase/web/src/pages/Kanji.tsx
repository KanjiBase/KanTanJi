import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiUrl, get, query } from "../api/client";
import type { AssetData, Entity, Health, HistoryEntry, KanjiDetail, Page } from "../api/types";
import { useI18n } from "../i18n";
import { Cell, Empty, ErrorBox, LabelChip, Loading, Reading, Ruby, RubyText, Tabs, timeAgo } from "../components/ui";
import { FieldDiffTable } from "../components/diff";
import { FindingList } from "../components/findings";
import { ImportanceLegend, importanceClass, importanceTitle, KanjiEditor, TagChips } from "../components/editor";
import { readingList } from "../lib/readings";

function History({ id }: { id: string }) {
  const { t, lang } = useI18n();
  const history = useQuery({ queryKey: ["history", id], queryFn: () => get<HistoryEntry[]>(`/entities/${id}/history`) });
  if (history.isLoading) return <Loading />;
  return (
    <div className="stack">
      {history.data?.map((h) => (
        <div key={h.revision_id} className="change">
          <div className="change-head">
            <Link to={`/history/${h.revision_id}`}>r{h.revision_id}</Link>
            <span>{h.message}</span>
            <span className="faint">
              {t("by {who}", { who: h.proposer || "?" })}
              {h.merged_by && ` · ${t("merged by {who}", { who: h.merged_by })}`} · {timeAgo(h.created_at, lang)}
            </span>
          </div>
          <FieldDiffTable diff={h.diff} />
        </div>
      ))}
    </div>
  );
}

export function KanjiPage() {
  const { char = "" } = useParams();
  const { t, lang } = useI18n();
  const [params] = useSearchParams();
  // `?edit=1` (e.g. from Data health) opens the editor straight away.
  const [editing, setEditing] = useState(params.get("edit") === "1");
  const [tab, setTab] = useState<"words" | "issues" | "history" | "files">("words");
  const [showFurigana, setShowFurigana] = useState(true);
  const detail = useQuery({
    queryKey: ["kanji", char],
    queryFn: () => get<KanjiDetail>(`/kanji/${encodeURIComponent(char)}`),
    retry: false,
  });
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/checks/health") });
  const assets = useQuery({
    queryKey: ["entities", "asset"],
    queryFn: () => get<Page<Entity<AssetData>>>(`/entities${query({ type: "asset", limit: 1000 })}`),
  });
  useEffect(() => setEditing(params.get("edit") === "1"), [char]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const hash = window.location.hash.slice(1);
    if (hash) document.getElementById(hash)?.scrollIntoView({ block: "center" });
  }, [detail.data]);

  if (detail.isLoading) return <Loading />;
  if (detail.error) {
    return (
      <Empty>
        <p>{t("Kanji {char} is not in the database yet.", { char })}</p>
        <Link className="btn primary" to={`/kanji/new?char=${encodeURIComponent(char)}`}>
          {t("Add it")}
        </Link>
      </Empty>
    );
  }
  const d = detail.data!;
  const k = d.kanji.data;
  const ids = new Set([d.kanji.id, ...d.vocab.map((v) => v.id)]);
  const findings = (health.data?.findings ?? []).filter((f) => ids.has(f.entity_id));
  const files = (assets.data?.items ?? []).filter((a) => a.data.links.some((l) => ids.has(l.entity_id)));
  const ref = d.reference;
  const meaning = k.meaning[lang] ?? Object.values(k.meaning)[0];
  const onyomi = readingList(k.onyomi);
  const kunyomi = readingList(k.kunyomi);

  return (
    <>
      <div className="row" style={{ alignItems: "flex-start", gap: 24, marginBottom: 8 }}>
        <Cell char={k.char} size="xl" />
        <div className="stack" style={{ flex: 1, gap: 10, minWidth: 240 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h1 style={{ fontSize: 34 }}>{meaning || <span className="faint">{t("no meaning yet")}</span>}</h1>
            {!editing && (
              <button className="btn primary" onClick={() => setEditing(true)}>
                {t("Edit")}
              </button>
            )}
          </div>
          {Object.entries(k.meaning)
            .filter(([l]) => l !== lang)
            .map(([l, m]) => (
              <span key={l} className="muted">
                {l}: {m}
              </span>
            ))}
          <dl className="kv">
            <dt>{t("On'yomi")}</dt>
            <dd className="readings">{onyomi.length ? onyomi.map((r) => <span key={r.text} className={r.significance ? "minor" : undefined} title={r.significance ? t("Minor reading") : undefined}><Reading value={r.text} /></span>) : "—"}</dd>
            <dt>{t("Kun'yomi")}</dt>
            <dd className="readings">{kunyomi.length ? kunyomi.map((r) => <span key={r.text} className={r.significance ? "minor" : undefined} title={r.significance ? t("Minor reading") : undefined}><Reading value={r.text} /></span>) : "—"}</dd>
            {ref.radical && (
              <>
                <dt>{t("Radical")}</dt>
                <dd className="row">
                  <Cell char={ref.radical.radical} size="xs" />
                  <span>
                    {ref.radical.number}. {ref.radical.meaning[lang] ?? ref.radical.meaning.en}
                    {ref.radical.variants.length > 0 && <span className="faint jp"> ({ref.radical.variants.join(" ")})</span>}
                    {ref.radical_source === "manual" && <span className="pill">{t("set by hand")}</span>}
                  </span>
                </dd>
              </>
            )}
            {!!k.tags?.length && (
              <>
                <dt>{t("Tags")}</dt>
                <dd>
                  <TagChips tags={k.tags} />
                </dd>
              </>
            )}
            {ref.kanjidic && (
              <>
                <dt>{t("Reference")}</dt>
                <dd className="faint">
                  {[
                    ref.kanjidic.strokes && t("{n} strokes", { n: ref.kanjidic.strokes }),
                    ref.kanjidic.grade && t("grade {n}", { n: ref.kanjidic.grade }),
                    // KANJIDIC2 keeps the pre-2010 JLPT levels 1–4; the N-level is a jlpt: tag.
                    ref.kanjidic.jlpt && t("old JLPT {n}", { n: ref.kanjidic.jlpt }),
                    ref.kanjidic.en.slice(0, 4).join(", "),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </dd>
              </>
            )}
          </dl>
          {k.significance > 0 && <span className="pill warning">{t("Kept out of generated material")}</span>}
          {k.notes.length > 0 && (
            <div className="note-list">
              {k.notes.map((n, i) => (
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
          )}
          {d.open_proposals.length > 0 && (
            <div className="row">
              <span className="pill indigo">{t("Pending proposals")}</span>
              {d.open_proposals.map((id) => (
                <Link key={id} to={`/proposals/${id}`}>
                  #{id}
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      {editing ? (
        <>
          <h2>{t("Edit {char}", { char: k.char })}</h2>
          <KanjiEditor original={d.kanji} words={d.vocab} kanjidic={ref.kanjidic} onCancel={() => setEditing(false)} />
        </>
      ) : (
        <>
          <Tabs
            value={tab}
            onChange={setTab}
            tabs={[
              ["words", `${t("Words")} (${d.vocab.length})`],
              ["issues", `${t("Issues")} (${findings.length})`],
              ["files", `${t("Files")} (${files.length})`],
              ["history", t("History")],
            ]}
          />
          {tab === "words" && (
            <>
              <div className="row" style={{ marginBottom: 8, justifyContent: "space-between" }}>
                <label className="check">
                  <input type="checkbox" checked={showFurigana} onChange={(e) => setShowFurigana(e.target.checked)} />
                  {t("Show furigana")}
                </label>
                <ImportanceLegend />
              </div>
              {d.vocab.length ? (
                <div className="panel flush scroll-x">
                  <table className="words">
                    <tbody>
                      {d.vocab.map((w) => (
                        <tr key={w.id} id={w.id}>
                          <td className={`w ${importanceClass(w.data.significance)}`} title={importanceTitle(w.data.significance, t)}>
                            <Ruby text={w.data.tango} hidden={!showFurigana} />
                          </td>
                          <td>
                            <div>{w.data.meaning[lang] ?? Object.values(w.data.meaning)[0]}</div>
                            <div>
                              {w.data.labels.map((l) => (
                                <LabelChip key={l} label={l} />
                              ))}
                              <TagChips tags={w.data.tags} />
                            </div>
                            {w.data.examples.map((ex, i) => (
                              <div key={i} className="faint example">
                                <Ruby text={ex.text} hidden={!showFurigana} /> {ex.translation}
                              </div>
                            ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty>{t("No words yet.")}</Empty>
              )}
            </>
          )}
          {tab === "issues" && (
            <div className="panel flush">
              <FindingList findings={findings} empty={t("No issues found for this kanji.")} />
            </div>
          )}
          {tab === "files" && (
            <div className="cards">
              {files.map((a) => (
                <div key={a.id} className="panel stack" style={{ gap: 6 }}>
                  {a.data.mime.startsWith("image/") ? (
                    <img src={apiUrl(`/files/${a.data.file}`)} alt={a.data.title} style={{ width: "100%", maxHeight: 180, objectFit: "contain" }} />
                  ) : a.data.mime.startsWith("audio/") ? (
                    <audio controls src={apiUrl(`/files/${a.data.file}`)} />
                  ) : (
                    <a href={apiUrl(`/files/${a.data.file}`)}>{t("Open file")}</a>
                  )}
                  <b>{a.data.title}</b>
                  {a.data.description && <span className="muted">{a.data.description}</span>}
                  <span className="row">
                    <span className={`pill ${a.data.license === "unknown" ? "warning" : ""}`}>{t(`license.${a.data.license}`)}</span>
                    {a.data.attribution && <span className="faint">{a.data.attribution}</span>}
                  </span>
                </div>
              ))}
              {!files.length && <Empty>{t("No files attached. Use Edit to attach images, audio or worksheets.")}</Empty>}
            </div>
          )}
          {tab === "history" && <History id={d.kanji.id} />}
        </>
      )}
      <ErrorBox error={health.error} />
    </>
  );
}

/** /entity/:id — resolves any entry to the page that shows it. */
export function EntityRedirect() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const entity = useQuery({ queryKey: ["entity", id], queryFn: () => get<Entity>(`/entities/${id}`), retry: false });
  useEffect(() => {
    const e = entity.data;
    if (!e) return;
    if (e.type === "kanji") navigate(`/kanji/${encodeURIComponent(e.key)}`, { replace: true });
    else if (e.type === "vocab") {
      const word = e.data as { kanji: string | null; anchor?: string | null };
      const home = word.kanji ?? word.anchor;
      navigate(home ? `/kanji/${encodeURIComponent(home)}#${e.id}` : `/kana#${e.id}`, { replace: true });
    } else if (e.type === "collection") navigate(`/orderings/${e.id}`, { replace: true });
  }, [entity.data, navigate]);
  if (entity.error) return <Navigate to="/" replace />;
  return <Loading />;
}
