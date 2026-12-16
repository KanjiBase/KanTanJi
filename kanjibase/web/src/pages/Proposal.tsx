import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, get, post, put, query } from "../api/client";
import type { KanjiData, Meta, ProposalChange, ProposalDetail, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { DocumentView, FieldDiffTable, describe, fieldName } from "../components/diff";
import { KanjiPanel, WordEditor, emptyKanji, emptyWord, wordHome, type WordRow } from "../components/editor";
import { normalizeKanji } from "../lib/readings";
import { fieldAt, withFieldAt } from "../lib/docdiff";
import { FindingList, entityLink } from "../components/findings";
import { Empty, ErrorBox, Loading, SeverityPills, Tabs, Who, timeAgo, useToast } from "../components/ui";
import { ChangeCounts } from "./Proposals";

const PAGE = 100;

type Choice = "head" | "proposed";

/** Reviewer picks, per conflicting field, which version wins. */
function ConflictResolver({
  change,
  onResolve,
}: {
  change: ProposalChange;
  onResolve: (doc: Record<string, unknown>) => void;
}) {
  const { t } = useI18n();
  const fields = change.conflicts.filter((f) => f !== "*");
  const [choices, setChoices] = useState<Record<string, Choice>>(() => Object.fromEntries(fields.map((f) => [f, "proposed"])));
  const head = change.head ?? {};
  const proposed = change.data ?? {};
  const result = useMemo(() => {
    let doc: Record<string, unknown> = { ...(change.result ?? head) };
    for (const f of fields) doc = withFieldAt(doc, f, fieldAt(choices[f] === "head" ? head : proposed, f));
    return doc;
  }, [choices, change.result, head, proposed, fields]);

  if (!fields.length) {
    return (
      <div className="stack" style={{ padding: 14 }}>
        <span>{t("The entry was edited after this proposal deleted it. Look at the current version before removing it.")}</span>
      </div>
    );
  }
  return (
    <div className="stack" style={{ padding: 14, background: "var(--warn-bg)" }}>
      <b>{t("Both this proposal and a later change edited the same fields. Choose what to keep:")}</b>
      {fields.map((f) => (
        <div key={f} className="stack" style={{ gap: 6 }}>
          <span className="muted">{fieldName(f, t)}</span>
          <div className="side">
            {(["head", "proposed"] as Choice[]).map((c) => (
              <label key={c} className="check panel" style={{ padding: 8, borderColor: choices[f] === c ? "var(--indigo)" : undefined }}>
                <input type="radio" name={`${change.id}-${f}`} checked={choices[f] === c} onChange={() => setChoices({ ...choices, [f]: c })} />
                <span>
                  <span className="faint">{c === "head" ? t("Current data") : t("This proposal")}</span>
                  <div className="jp" style={{ whiteSpace: "pre-wrap" }}>
                    {describe(fieldAt(c === "head" ? head : proposed, f))}
                  </div>
                </span>
              </label>
            ))}
          </div>
        </div>
      ))}
      <div>
        <button className="btn primary" onClick={() => onResolve(result)}>
          {t("Use these choices")}
        </button>
      </div>
    </div>
  );
}

/** Edits a proposed document with the same forms used to write it; entity types
 * without a form (assets, orderings...) fall back to the raw document. */
function ChangeEditor({
  change,
  value,
  onSave,
  onCancel,
}: {
  change: ProposalChange;
  value: Record<string, unknown>;
  onSave: (v: Record<string, unknown>) => void | Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useI18n();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  const [kanji, setKanji] = useState<KanjiData>(() => normalizeKanji({ ...emptyKanji(), ...structuredClone(value) } as KanjiData));
  const [word, setWord] = useState<WordRow>(() => ({
    id: change.entity_id,
    isNew: change.op === "create",
    removed: false,
    data: { ...emptyWord(null, 0), ...structuredClone(value) } as VocabData,
  }));
  const [text, setText] = useState(JSON.stringify(value, null, 2));
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const kind = change.entity_type === "kanji" || change.entity_type === "vocab" ? change.entity_type : "json";
  const current = (): Record<string, unknown> =>
    kind === "kanji" ? (kanji as unknown as Record<string, unknown>) : kind === "vocab" ? (word.data as unknown as Record<string, unknown>) : JSON.parse(text);
  return (
    <div className="stack" style={{ padding: 14 }}>
      {kind === "kanji" && (
        <KanjiPanel kanji={kanji} onChange={setKanji} onCharChange={change.op === "create" ? (char) => setKanji({ ...kanji, char }) : undefined} />
      )}
      {kind === "vocab" && (
        <section className="panel">
          <WordEditor row={word} index={0} count={1} meta={meta.data} issues={[]} onChange={setWord} homeField home={wordHome(change.base as Partial<VocabData> | null)} />
        </section>
      )}
      {kind === "json" && (
        <textarea className="textarea jp" style={{ minHeight: 220, fontSize: 14 }} value={text} onChange={(e) => setText(e.target.value)} aria-label={t("Document")} />
      )}
      <ErrorBox error={error} />
      <div className="row">
        <button
          className="btn primary"
          disabled={saving}
          onClick={async () => {
            setError(null);
            setSaving(true);
            try {
              await onSave(current());
            } catch (e) {
              // The editor stays open with the edits, so a rejected document is not lost.
              setError(e);
              setSaving(false);
            }
          }}
        >
          {t("Save")}
        </button>
        <button className="btn ghost" onClick={onCancel}>
          {t("Cancel")}
        </button>
      </div>
    </div>
  );
}

function ChangeCard({
  change,
  issues,
  selectable,
  selected,
  onToggle,
  canEdit,
  override,
  onOverride,
  onEdit,
}: {
  change: ProposalChange;
  issues: number;
  selectable: boolean;
  selected: boolean;
  onToggle: () => void;
  canEdit: boolean;
  override?: Record<string, unknown>;
  onOverride: (doc: Record<string, unknown> | undefined) => void;
  onEdit: (doc: Record<string, unknown>) => Promise<unknown>;
}) {
  const { t } = useI18n();
  const [compareHead, setCompareHead] = useState(change.state === "rebased" || change.state === "conflict");
  const [editing, setEditing] = useState(false);
  const pending = change.status === "pending";
  // Saved edits come back from the server as the new diff. An entry that is gone
  // or already exists cannot be rebased on: only the merge can apply that edit.
  const mergeOnly = change.state === "gone" || change.state === "exists";
  const link = change.target
    ? `/entity/${change.target.id}`
    : entityLink({ entity_type: change.entity_type, key: change.key, entity_id: change.entity_id });
  const opLabel = { create: t("Added"), update: t("Edited"), delete: t("Removed") }[change.op];
  const diff = compareHead && change.diff_from_head ? change.diff_from_head : change.diff;

  return (
    <div className={`change ${change.op} ${pending ? "" : "decided"}`} id={`c${change.id}`}>
      <div className="change-head">
        {selectable && pending && <input type="checkbox" checked={selected} onChange={onToggle} aria-label={t("Select change")} />}
        <span className={`pill ${change.op === "create" ? "add" : change.op === "delete" ? "del" : "indigo"}`}>{opLabel}</span>
        <span className="faint">{t(change.entity_type)}</span>
        {link && change.op !== "create" ? (
          <Link to={link} className="key">
            {change.key}
          </Link>
        ) : (
          <span className="key">{change.key}</span>
        )}
        {change.state && change.state !== "clean" && pending && (
          <span className={`pill ${change.state === "rebased" ? "info" : "warning"}`} title={t(`state.${change.state}.hint`)}>
            {t(`state.${change.state}`)}
          </span>
        )}
        {!pending && <span className={`pill ${change.status === "accepted" ? "add" : ""}`}>{t(`change.${change.status}`)}</span>}
        {issues > 0 && <span className="pill warning">{t("{n} issues", { n: issues })}</span>}
        {override && <span className="pill indigo">{t("edited by reviewer")}</span>}
        <span style={{ flex: 1 }} />
        {change.op === "update" && change.diff_from_head && (change.state === "rebased" || change.state === "conflict") && (
          <button className="btn small ghost" onClick={() => setCompareHead(!compareHead)}>
            {compareHead ? t("Compare with what the author saw") : t("Compare with current data")}
          </button>
        )}
        {pending && change.op !== "delete" && (canEdit || selectable) && !editing && (
          <button className="btn small ghost" onClick={() => setEditing(true)}>
            {t("Edit")}
          </button>
        )}
      </div>
      {editing ? (
        <ChangeEditor
          change={change}
          value={override ?? change.result ?? change.data ?? {}}
          onCancel={() => setEditing(false)}
          onSave={async (doc) => {
            if (canEdit && !mergeOnly) await onEdit(doc);
            else onOverride(doc);
            setEditing(false);
          }}
        />
      ) : override ? (
        <DocumentView data={override} />
      ) : change.op === "create" ? (
        <DocumentView data={change.data ?? {}} />
      ) : change.op === "delete" ? (
        <div style={{ textDecoration: "line-through", opacity: 0.7 }}>
          <DocumentView data={change.base ?? {}} />
        </div>
      ) : (
        <FieldDiffTable diff={diff} conflicts={pending ? change.conflicts : []} />
      )}
      {pending && change.state === "conflict" && !override && !editing && <ConflictResolver change={change} onResolve={(doc) => void onEdit(doc).catch(() => undefined)} />}
      {pending && (change.state === "gone" || change.state === "exists") && (
        <div className="error-box" style={{ borderRadius: 0 }}>{t(`state.${change.state}.hint`)}</div>
      )}
    </div>
  );
}

export function ProposalPage() {
  const { id = "" } = useParams();
  const { t, lang } = useI18n();
  const toast = useToast();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"changes" | "checks" | "conversation">("changes");
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [overrides, setOverrides] = useState<Record<number, Record<string, unknown>>>({});
  const [message, setMessage] = useState("");
  const [reason, setReason] = useState("");
  const [comment, setComment] = useState("");

  const key = ["proposal", id, offset, filter, stateFilter];
  const detail = useQuery({
    queryKey: key,
    queryFn: () => get<ProposalDetail>(`/proposals/${id}${query({ offset, limit: PAGE, q: filter, state: stateFilter })}`),
    placeholderData: (prev) => prev,
  });

  const refresh = (data?: ProposalDetail) => {
    if (data) qc.setQueryData(key, data);
    qc.invalidateQueries({ queryKey: ["proposal", id] });
    qc.invalidateQueries({ queryKey: ["proposals"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
    // Merged changes show on kanji pages (a moved word on two of them).
    qc.invalidateQueries({ queryKey: ["kanji"] });
    qc.invalidateQueries({ queryKey: ["kana"] });
  };

  const act = useMutation({
    mutationFn: async (action: "merge" | "merge-selected" | "reject" | "reject-selected" | "request" | "withdraw" | "comment") => {
      const ids = [...selected];
      switch (action) {
        case "merge":
        case "merge-selected": {
          const body = {
            change_ids: action === "merge-selected" ? ids : null,
            message: message || null,
            overrides: Object.keys(overrides).length ? overrides : null,
          };
          return (await post<{ proposal: ProposalDetail }>(`/proposals/${id}/merge`, body)).proposal;
        }
        case "reject":
        case "reject-selected":
          return post<ProposalDetail>(`/proposals/${id}/reject`, { change_ids: action === "reject-selected" ? ids : null, reason });
        case "request":
          return post<ProposalDetail>(`/proposals/${id}/request-changes`, { reason });
        case "withdraw":
          return post<ProposalDetail>(`/proposals/${id}/withdraw`);
        case "comment":
          return post<ProposalDetail>(`/proposals/${id}/comments`, { body: comment });
      }
    },
    onSuccess: (data, action) => {
      setSelected(new Set());
      setOverrides({});
      setReason("");
      setComment("");
      refresh();
      const messages: Record<string, string> = {
        merge: t("Merged."),
        "merge-selected": t("Selected changes merged."),
        reject: t("Rejected."),
        "reject-selected": t("Selected changes rejected."),
        request: t("Changes requested."),
        withdraw: t("Withdrawn."),
        comment: t("Comment added."),
      };
      toast(messages[action]);
      void data;
    },
  });

  const edit = useMutation({
    mutationFn: ({ changeId, data }: { changeId: number; data: Record<string, unknown> }) =>
      put<ProposalDetail>(`/proposals/${id}/changes/${changeId}`, { data }),
    onSuccess: () => {
      refresh();
      toast(t("Change updated."));
    },
  });

  if (detail.isLoading) return <Loading />;
  if (detail.error) return <ErrorBox error={detail.error} />;
  const p = detail.data!;
  const issuesByEntity = new Map<string, number>();
  for (const f of p.checks?.introduced ?? []) issuesByEntity.set(f.entity_id, (issuesByEntity.get(f.entity_id) ?? 0) + 1);
  const pending = p.change_status.pending;
  const conflictDetails = act.error instanceof ApiError && Array.isArray(act.error.details) ? (act.error.details as { change_id: number; key: string; state: string }[]) : [];
  const blocked = (p.states.conflict ?? 0) + (p.states.gone ?? 0) + (p.states.exists ?? 0) - Object.keys(overrides).length;

  return (
    <>
      <div className="stack" style={{ gap: 8, marginBottom: 6 }}>
        <div className="row">
          <Link to="/proposals" className="faint">
            ← {t("Proposals")}
          </Link>
        </div>
        <h1>
          {p.title} <span className="faint" style={{ fontSize: 24 }}>#{p.id}</span>
        </h1>
        <div className="row">
          <span className={`status ${p.status}`}>{t(`status.${p.status}`)}</span>
          <Who author={p.author} />
          <span className="faint">
            {t("opened {when}", { when: timeAgo(p.created_at, lang) })}
            {p.source !== "web" && ` · ${t(`source.${p.source}`)}`}
            {p.base_revision_id && ` · ${t("based on r{n}", { n: p.base_revision_id })}`}
            {p.merged_revision_id && (
              <>
                {" · "}
                <Link to={`/history/${p.merged_revision_id}`}>{t("merged as r{n}", { n: p.merged_revision_id })}</Link>
              </>
            )}
            {p.resolved_by && ` · ${p.resolved_by}`}
          </span>
          <ChangeCounts counts={p.counts} />
        </div>
        {p.author.email && <span className="faint">{t("Contact")}: {p.author.email}</span>}
        {p.overlapping_proposals.length > 0 && (
          <div className="pill warning" style={{ alignSelf: "flex-start" }}>
            {t("Other open proposals touch the same entries:")}{" "}
            {p.overlapping_proposals.map((o) => (
              <Link key={o} to={`/proposals/${o}`} style={{ marginLeft: 4 }}>
                #{o}
              </Link>
            ))}
          </div>
        )}
      </div>

      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          ["changes", `${t("Changes")} (${p.change_total})`],
          ["checks", <span key="c" className="row" style={{ gap: 6 }}>{t("Checks")} {p.checks && <SeverityPills counts={p.checks.summary.introduced} />}</span>],
          ["conversation", `${t("Conversation")} (${p.comments.length})`],
        ]}
      />

      <div className="grid2">
        <div>
          {tab === "changes" && (
            <>
              <div className="row" style={{ marginBottom: 12 }}>
                <input
                  className="input"
                  style={{ maxWidth: 220 }}
                  placeholder={t("Filter by kanji or word")}
                  value={filter}
                  onChange={(e) => {
                    setFilter(e.target.value);
                    setOffset(0);
                  }}
                />
                {Object.entries(p.states).map(([s, n]) => (
                  <button
                    key={s}
                    className={`btn small ${stateFilter === s ? "primary" : ""}`}
                    onClick={() => {
                      setStateFilter(stateFilter === s ? "" : s);
                      setOffset(0);
                    }}
                  >
                    {t(`state.${s}`)} {n}
                  </button>
                ))}
                {p.permissions.review && pending > 0 && (
                  <button
                    className="btn small ghost"
                    onClick={() => setSelected(selected.size ? new Set() : new Set(p.changes.filter((c) => c.status === "pending").map((c) => c.id)))}
                  >
                    {selected.size ? t("Clear selection") : t("Select all on this page")}
                  </button>
                )}
              </div>
              {p.changes.map((c) => (
                <ChangeCard
                  key={c.id}
                  change={c}
                  issues={issuesByEntity.get(c.entity_id) ?? 0}
                  selectable={p.permissions.review}
                  selected={selected.has(c.id)}
                  onToggle={() => {
                    const next = new Set(selected);
                    if (next.has(c.id)) next.delete(c.id);
                    else next.add(c.id);
                    setSelected(next);
                  }}
                  canEdit={p.permissions.edit}
                  override={overrides[c.id]}
                  onOverride={(doc) => {
                    const next = { ...overrides };
                    if (doc) next[c.id] = doc;
                    else delete next[c.id];
                    setOverrides(next);
                  }}
                  onEdit={(doc) => edit.mutateAsync({ changeId: c.id, data: doc })}
                />
              ))}
              {!p.changes.length && <Empty>{t("No changes match.")}</Empty>}
              {p.change_total > PAGE && (
                <div className="row" style={{ justifyContent: "center", marginTop: 14 }}>
                  <button className="btn" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                    {t("Previous")}
                  </button>
                  <span className="faint">
                    {offset + 1}–{Math.min(offset + PAGE, p.change_total)} / {p.change_total}
                  </span>
                  <button className="btn" disabled={offset + PAGE >= p.change_total} onClick={() => setOffset(offset + PAGE)}>
                    {t("Next")}
                  </button>
                </div>
              )}
              <ErrorBox error={edit.error} />
            </>
          )}

          {tab === "checks" &&
            (p.checks ? (
              <div className="stack">
                <section className="panel flush">
                  <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--rule)" }}>
                    <b>{t("New issues this proposal would bring")}</b>
                  </div>
                  <FindingList findings={p.checks.introduced} empty={t("None — nice.")} />
                </section>
                <section className="panel flush">
                  <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--rule)" }}>
                    <b>{t("Issues it fixes")}</b>
                  </div>
                  <FindingList findings={p.checks.resolved} tone="resolved" empty={t("None.")} />
                </section>
                <section className="panel flush">
                  <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--rule)" }}>
                    <b>{t("Issues already there on these entries")}</b>
                  </div>
                  <FindingList findings={p.checks.remaining} empty={t("None.")} />
                </section>
              </div>
            ) : (
              <Empty>{t("Nothing pending to check.")}</Empty>
            ))}

          {tab === "conversation" && (
            <div className="stack">
              {p.description && (
                <div className="panel">
                  <div className="faint">{p.author.name}</div>
                  <div style={{ whiteSpace: "pre-wrap" }}>{p.description}</div>
                </div>
              )}
              {p.comments.map((c) => (
                <div key={c.id} className="panel">
                  <div className="faint">
                    {c.author} · {timeAgo(c.created_at, lang)}
                  </div>
                  <div style={{ whiteSpace: "pre-wrap" }}>{c.body}</div>
                </div>
              ))}
              <div className="panel stack">
                <textarea className="textarea" value={comment} onChange={(e) => setComment(e.target.value)} placeholder={t("Write a comment")} aria-label={t("Comment")} />
                <div>
                  <button className="btn" disabled={!comment.trim() || act.isPending} onClick={() => act.mutate("comment")}>
                    {t("Comment")}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

        <aside className="stack sticky">
          {p.permissions.review && pending > 0 && (
            <section className="panel stack">
              <b>{t("Review")}</b>
              <span className="faint">
                {t("{n} pending changes", { n: pending })}
                {selected.size > 0 && ` · ${t("{n} selected", { n: selected.size })}`}
              </span>
              {blocked > 0 && <div className="pill warning">{t("{n} change(s) need resolving before merging everything.", { n: blocked })}</div>}
              <label className="field">
                <span>{t("Merge message (optional)")}</span>
                <input className="input" value={message} onChange={(e) => setMessage(e.target.value)} placeholder={p.title} />
              </label>
              <div className="row">
                <button className="btn add" disabled={act.isPending} onClick={() => act.mutate(selected.size ? "merge-selected" : "merge")}>
                  {selected.size ? t("Merge selected ({n})", { n: selected.size }) : t("Merge all")}
                </button>
              </div>
              <label className="field">
                <span>{t("Reason (for rejecting or requesting changes)")}</span>
                <textarea className="textarea" style={{ minHeight: 60 }} value={reason} onChange={(e) => setReason(e.target.value)} />
              </label>
              <div className="row">
                <button className="btn danger" disabled={act.isPending} onClick={() => act.mutate(selected.size ? "reject-selected" : "reject")}>
                  {selected.size ? t("Reject selected") : t("Reject all")}
                </button>
                <button className="btn" disabled={act.isPending || !reason.trim()} onClick={() => act.mutate("request")}>
                  {t("Request changes")}
                </button>
              </div>
            </section>
          )}
          {p.permissions.withdraw && (
            <section className="panel stack">
              <span className="faint">{t("This is your proposal. You can edit its changes until it is reviewed.")}</span>
              <div>
                <button className="btn danger" disabled={act.isPending} onClick={() => act.mutate("withdraw")}>
                  {t("Withdraw")}
                </button>
              </div>
            </section>
          )}
          {act.error && (
            <div className="error-box">
              {act.error.message}
              {conflictDetails.length > 0 && (
                <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                  {conflictDetails.map((d) => (
                    <li key={d.change_id}>
                      <a href={`#c${d.change_id}`}>{d.key}</a> — {t(`state.${d.state}`)}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {p.checks && (
            <section className="panel stack" style={{ gap: 6 }}>
              <b>{t("Checks")}</b>
              <div className="row">
                <span className="faint">{t("New")}</span> <SeverityPills counts={p.checks.summary.introduced} />
              </div>
              <div className="row">
                <span className="faint">{t("Fixed")}</span> <span className="pill add">{p.checks.resolved.length}</span>
              </div>
              <button className="btn small ghost" onClick={() => setTab("checks")}>
                {t("Show details")}
              </button>
            </section>
          )}
        </aside>
      </div>
    </>
  );
}
