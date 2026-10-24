import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, query } from "../api/client";
import type { AuthorGroup, Page, ProposalSummary } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { Empty, ErrorBox, Loading, SeverityPills, Tabs, Who, timeAgo, useToast } from "../components/ui";

type View = "open" | "changes_requested" | "merged" | "rejected" | "all";

export function ChangeCounts({ counts }: { counts: ProposalSummary["counts"] }) {
  return (
    <span className="row" style={{ gap: 4 }}>
      {counts.create > 0 && <span className="pill add">+{counts.create}</span>}
      {counts.update > 0 && <span className="pill indigo">~{counts.update}</span>}
      {counts.delete > 0 && <span className="pill del">−{counts.delete}</span>}
    </span>
  );
}

function authorKey(a: AuthorGroup): string {
  return a.author_id ? `user:${a.author_id}` : a.client ? `client:${a.client}` : a.name;
}

export function ProposalsPage() {
  const { t, lang } = useI18n();
  const { isReviewer } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const view = (params.get("view") as View) ?? "open";
  const author = params.get("author") ?? "";
  const source = params.get("source") ?? "";
  const sort = params.get("sort") ?? "trusted";
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [reason, setReason] = useState("");

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
    setSelected(new Set());
  };

  const list = useQuery({
    queryKey: ["proposals", view, author, source, sort],
    queryFn: () =>
      get<Page<ProposalSummary>>(
        `/proposals${query({
          open: view === "open" ? true : undefined,
          status: view === "open" || view === "all" ? undefined : view === "rejected" ? ["rejected", "withdrawn"] : [view],
          author,
          source,
          sort,
          limit: 500,
        })}`,
      ),
  });
  const authors = useQuery({ queryKey: ["proposal-authors"], queryFn: () => get<AuthorGroup[]>("/proposals/authors") });

  const bulk = useMutation({
    mutationFn: (action: "merge" | "reject") =>
      post<{ id: number; ok: boolean; error?: string }[]>("/proposals/bulk", { ids: [...selected], action, reason }),
    onSuccess: (results, action) => {
      const failed = results.filter((r) => !r.ok);
      toast(
        failed.length
          ? t("{ok} done, {bad} need attention (#{ids}).", { ok: results.length - failed.length, bad: failed.length, ids: failed.map((f) => f.id).join(", #") })
          : action === "merge"
            ? t("Merged {n} proposals.", { n: results.length })
            : t("Rejected {n} proposals.", { n: results.length }),
      );
      setSelected(new Set(failed.map((f) => f.id)));
      setReason("");
      qc.invalidateQueries();
    },
  });

  const items = list.data?.items ?? [];
  const selectable = isReviewer && (view === "open" || view === "changes_requested");
  const allSelected = items.length > 0 && items.every((p) => selected.has(p.id));
  const sortedAuthors = useMemo(() => [...(authors.data ?? [])].sort((a, b) => b.open - a.open), [authors.data]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Proposals")}</h1>
          <p className="lede">{t("Changes waiting for review. Anyone can propose; reviewers merge or reject, one at a time or in bulk.")}</p>
        </div>
      </div>

      <div className="grid2" style={{ gridTemplateColumns: "minmax(0,1fr) 260px" }}>
        <div>
          <Tabs<View>
            value={view}
            onChange={(v) => set("view", v === "open" ? "" : v)}
            tabs={[
              ["open", t("Open")],
              ["changes_requested", t("Changes requested")],
              ["merged", t("Merged")],
              ["rejected", t("Closed")],
              ["all", t("All")],
            ]}
          />
          <div className="row" style={{ marginBottom: 12 }}>
            <label className="row faint">
              {t("Sort")}
              <select className="select" style={{ width: "auto" }} value={sort} onChange={(e) => set("sort", e.target.value === "trusted" ? "" : e.target.value)}>
                <option value="trusted">{t("Signed-in first")}</option>
                <option value="updated">{t("Recently updated")}</option>
                <option value="created">{t("Newest")}</option>
                <option value="author">{t("By author")}</option>
                <option value="issues">{t("Most issues")}</option>
                <option value="size">{t("Largest")}</option>
              </select>
            </label>
            <label className="row faint">
              {t("Source")}
              <select className="select" style={{ width: "auto" }} value={source} onChange={(e) => set("source", e.target.value)}>
                <option value="">{t("Any")}</option>
                <option value="web">{t("Edits")}</option>
                <option value="csv">{t("Sheet imports")}</option>
                <option value="sheets">{t("Google Drive")}</option>
                <option value="autofix">{t("Automatic fixes")}</option>
              </select>
            </label>
            {author && (
              <button className="btn small" onClick={() => set("author", "")}>
                {t("Clear author filter")} ✕
              </button>
            )}
          </div>

          <ErrorBox error={list.error} />
          {list.isLoading ? (
            <Loading />
          ) : !items.length ? (
            <Empty>{view === "open" ? t("Nothing waiting for review.") : t("No proposals here.")}</Empty>
          ) : (
            <div className="panel flush scroll-x">
              <table className="table">
                <thead>
                  <tr>
                    {selectable && (
                      <th style={{ width: 32 }}>
                        <input
                          type="checkbox"
                          aria-label={t("Select all")}
                          checked={allSelected}
                          onChange={() => setSelected(allSelected ? new Set() : new Set(items.map((p) => p.id)))}
                        />
                      </th>
                    )}
                    <th>{t("Proposal")}</th>
                    <th>{t("Author")}</th>
                    <th>{t("Changes")}</th>
                    <th>{t("Checks")}</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((p) => (
                    <tr key={p.id} className={`clickable ${selected.has(p.id) ? "selected" : ""}`} onClick={() => navigate(`/proposals/${p.id}`)}>
                      {selectable && (
                        <td onClick={(e) => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            aria-label={t("Select #{id}", { id: p.id })}
                            checked={selected.has(p.id)}
                            onChange={() => {
                              const next = new Set(selected);
                              if (next.has(p.id)) next.delete(p.id);
                              else next.add(p.id);
                              setSelected(next);
                            }}
                          />
                        </td>
                      )}
                      <td>
                        <Link to={`/proposals/${p.id}`} onClick={(e) => e.stopPropagation()}>
                          <b>{p.title}</b>
                        </Link>{" "}
                        <span className="faint">#{p.id}</span>
                        <div className="faint">
                          <span className="jp">{p.keys.slice(0, 6).join("、")}</span>
                          {p.keys.length > 6 && "…"} · {timeAgo(p.updated_at, lang)}
                          {p.source !== "web" && ` · ${t(`source.${p.source}`)}`}
                          {p.comment_count > 0 && ` · 💬 ${p.comment_count}`}
                          {view !== "open" && (
                            <>
                              {" "}
                              · <span className={`status ${p.status}`}>{t(`status.${p.status}`)}</span>
                            </>
                          )}
                        </div>
                      </td>
                      <td>
                        <button
                          className="btn ghost small"
                          onClick={(e) => {
                            e.stopPropagation();
                            set("author", p.author.user_id ? `user:${p.author.user_id}` : p.author.client ? `client:${p.author.client}` : p.author.name);
                          }}
                          title={t("Show only this author")}
                        >
                          <Who author={p.author} />
                        </button>
                      </td>
                      <td>
                        <ChangeCounts counts={p.counts} />
                      </td>
                      <td>
                        <SeverityPills counts={p.check_summary} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {selectable && selected.size > 0 && (
            <div className="bulk" role="region" aria-label={t("Bulk actions")}>
              <b>{t("{n} selected", { n: selected.size })}</b>
              <input
                className="input"
                style={{ flex: 1, minWidth: 160, background: "transparent", color: "inherit", borderColor: "rgb(255 255 255 / 30%)" }}
                placeholder={t("Reason (shown to authors when rejecting)")}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <div className="row">
                <button className="btn primary" disabled={bulk.isPending} onClick={() => bulk.mutate("merge")}>
                  {t("Merge {n}", { n: selected.size })}
                </button>
                <button className="btn" disabled={bulk.isPending} onClick={() => bulk.mutate("reject")}>
                  {t("Reject {n}", { n: selected.size })}
                </button>
                <button className="btn ghost" onClick={() => setSelected(new Set())}>
                  {t("Clear")}
                </button>
              </div>
            </div>
          )}
        </div>

        <aside className="panel flush">
          <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--rule)" }}>
            <b>{t("Who is proposing")}</b>
            <div className="faint">{t("Open proposals per person. Guests are told apart by browser.")}</div>
          </div>
          {sortedAuthors.map((a) => {
            const key = authorKey(a);
            return (
              <button
                key={key}
                className="btn ghost"
                style={{ width: "100%", justifyContent: "space-between", borderRadius: 0, background: author === key ? "var(--indigo-soft)" : undefined }}
                onClick={() => set("author", author === key ? "" : key)}
                aria-pressed={author === key}
              >
                <Who author={{ name: a.name, user_id: a.author_id, client: a.client, anonymous: !a.author_id, username: null, role: null, email: null }} />
                <span className="pill">{a.open}</span>
              </button>
            );
          })}
          {!sortedAuthors.length && <div className="faint" style={{ padding: 14 }}>{t("Nobody yet.")}</div>}
        </aside>
      </div>
    </>
  );
}
