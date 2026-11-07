import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get, query } from "../api/client";
import type { Page, ProposalSummary } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { Empty, ErrorBox, Loading, SeverityPills, timeAgo } from "../components/ui";
import { ChangeCounts } from "./Proposals";

/** The viewer's own proposals; guests are recognised by this browser's token. */
export function MyProposalsPage() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const navigate = useNavigate();
  const list = useQuery({
    queryKey: ["proposals", "mine", user?.id ?? null],
    queryFn: () => get<Page<ProposalSummary>>(`/proposals${query({ author: "me", sort: "updated", limit: 500 })}`),
  });
  const items = list.data?.items ?? [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("My proposals")}</h1>
          <p className="lede">
            {user ? t("Changes you proposed, newest activity first.") : t("Proposals made from this browser. Sign in to keep them across devices.")}
          </p>
        </div>
      </div>

      <ErrorBox error={list.error} />
      {list.isLoading ? (
        <Loading />
      ) : !items.length ? (
        <Empty>{t("You have not proposed anything yet.")}</Empty>
      ) : (
        <div className="panel flush scroll-x">
          <table className="table">
            <thead>
              <tr>
                <th>{t("Proposal")}</th>
                <th>{t("Status")}</th>
                <th>{t("Changes")}</th>
                <th>{t("Checks")}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id} className="clickable" onClick={() => navigate(`/proposals/${p.id}`)}>
                  <td>
                    <Link to={`/proposals/${p.id}`} onClick={(e) => e.stopPropagation()}>
                      <b>{p.title}</b>
                    </Link>{" "}
                    <span className="faint">#{p.id}</span>
                    <div className="faint">
                      <span className="jp">{p.keys.slice(0, 6).join("、")}</span>
                      {p.keys.length > 6 && "…"} · {timeAgo(p.updated_at, lang)}
                      {p.comment_count > 0 && ` · 💬 ${p.comment_count}`}
                    </div>
                  </td>
                  <td>
                    <span className={`status ${p.status}`}>{t(`status.${p.status}`)}</span>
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
    </>
  );
}
