import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { ChangeOp, EntityType, FieldChange, Revision } from "../api/types";
import { useI18n } from "../i18n";
import { FieldDiffTable } from "../components/diff";
import { Empty, ErrorBox, Loading, timeAgo } from "../components/ui";

export function HistoryPage() {
  const { t, lang } = useI18n();
  const revisions = useQuery({ queryKey: ["revisions"], queryFn: () => get<Revision[]>("/revisions?limit=200") });
  return (
    <>
      <h1>{t("History")}</h1>
      <p className="lede">{t("Every merged change, newest first. Each revision can be opened to see exactly what changed.")}</p>
      <ErrorBox error={revisions.error} />
      {revisions.isLoading ? (
        <Loading />
      ) : !revisions.data?.length ? (
        <Empty>{t("Nothing merged yet.")}</Empty>
      ) : (
        <div className="panel flush">
          <table className="table">
            <tbody>
              {revisions.data.map((r) => (
                <tr key={r.id}>
                  <td style={{ width: 70 }}>
                    <Link to={`/history/${r.id}`}>r{r.id}</Link>
                  </td>
                  <td>
                    <Link to={`/history/${r.id}`}>{r.message}</Link>
                    <div className="faint">
                      {t("by {who}", { who: r.proposer || "?" })}
                      {r.merged_by && ` · ${t("merged by {who}", { who: r.merged_by })}`}
                      {r.proposal_id && (
                        <>
                          {" · "}
                          <Link to={`/proposals/${r.proposal_id}`}>#{r.proposal_id}</Link>
                        </>
                      )}
                    </div>
                  </td>
                  <td className="faint">{t("{n} changes", { n: r.change_count })}</td>
                  <td className="faint">{timeAgo(r.created_at, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

interface RevisionDetail extends Omit<Revision, "change_count"> {
  changes: { entity_id: string; entity_type: EntityType; key: string; op: ChangeOp; diff: FieldChange[] }[];
}

export function RevisionPage() {
  const { id = "" } = useParams();
  const { t, lang } = useI18n();
  const revision = useQuery({ queryKey: ["revision", id], queryFn: () => get<RevisionDetail>(`/revisions/${id}`) });
  if (revision.isLoading) return <Loading />;
  if (revision.error) return <ErrorBox error={revision.error} />;
  const r = revision.data!;
  return (
    <>
      <Link to="/history" className="faint">
        ← {t("History")}
      </Link>
      <h1>
        r{r.id} {r.message}
      </h1>
      <p className="lede">
        {t("by {who}", { who: r.proposer || "?" })}
        {r.merged_by && ` · ${t("merged by {who}", { who: r.merged_by })}`} · {timeAgo(r.created_at, lang)}
        {r.proposal_id && (
          <>
            {" · "}
            <Link to={`/proposals/${r.proposal_id}`}>{t("proposal #{id}", { id: r.proposal_id })}</Link>
          </>
        )}
      </p>
      {r.changes.map((c) => (
        <div key={c.entity_id} className={`change ${c.op}`}>
          <div className="change-head">
            <span className={`pill ${c.op === "create" ? "add" : c.op === "delete" ? "del" : "indigo"}`}>{t({ create: "Added", update: "Edited", delete: "Removed" }[c.op])}</span>
            <span className="faint">{t(c.entity_type)}</span>
            <Link className="key" to={`/entity/${c.entity_id}`}>
              {c.key}
            </Link>
          </div>
          <FieldDiffTable diff={c.diff} />
        </div>
      ))}
    </>
  );
}
