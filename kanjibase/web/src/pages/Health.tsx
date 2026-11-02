import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post } from "../api/client";
import type { Health, ProposalSummary, Rule, Severity } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { FindingRow } from "../components/findings";
import { Empty, ErrorBox, Loading, SeverityPills, useToast } from "../components/ui";

const COLORS: Record<Severity, string> = { error: "var(--del)", warning: "var(--warn)", info: "var(--info)" };
const SHOW = 300;

export function HealthPage() {
  const { t } = useI18n();
  const { isReviewer } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [rule, setRule] = useState("");
  const [severity, setSeverity] = useState<Severity | "">("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/checks/health") });
  const rules = useQuery({ queryKey: ["rules"], queryFn: () => get<Rule[]>("/checks/rules"), staleTime: Infinity });
  const ruleMap = useMemo(() => new Map((rules.data ?? []).map((r) => [r.code, r])), [rules.data]);

  const findings = useMemo(
    () => (health.data?.findings ?? []).filter((f) => (!rule || f.rule === rule) && (!severity || f.severity === severity)),
    [health.data, rule, severity],
  );
  const fixable = findings.filter((f) => f.fix && f.proposal == null);
  const safe = fixable.filter((f) => f.fix?.safe);

  const onProposed = (p: ProposalSummary) => {
    toast(t("Proposal #{id} opened with {n} fixes.", { id: p.id, n: p.counts.update + p.counts.delete }));
    setSelected(new Set());
    qc.invalidateQueries({ queryKey: ["proposals"] });
    qc.invalidateQueries({ queryKey: ["health"] });
    navigate(`/proposals/${p.id}`);
  };
  const fix = useMutation({
    mutationFn: () => post<ProposalSummary>("/checks/fixes", { finding_ids: [...selected] }),
    onSuccess: onProposed,
  });
  const autofix = useMutation({
    mutationFn: () => post<ProposalSummary>("/checks/autofix", { rule: rule || undefined, severity: severity || undefined }),
    onSuccess: onProposed,
  });
  const suppress = useMutation({
    mutationFn: (id: string) => post("/checks/suppressions", { finding_id: id, reason: window.prompt(t("Why is this fine? (optional)")) ?? "" }),
    onSuccess: () => {
      toast(t("Marked as intended. It will not be reported again."));
      qc.invalidateQueries({ queryKey: ["health"] });
    },
  });

  if (health.isLoading) return <Loading />;
  const h = health.data;
  const max = Math.max(1, ...Object.values(h?.by_rule ?? {}));
  const byRule = Object.entries(h?.by_rule ?? {}).sort((a, b) => b[1] - a[1]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Data health")}</h1>
          <p className="lede">
            {t("Problems found across all data: duplicates, missing readings, formatting, readings the dictionaries do not know. Pick findings with a fix and turn them into one proposal.")}
          </p>
        </div>
        {h && <SeverityPills counts={h.summary} zero />}
      </div>
      <ErrorBox error={health.error} />
      {h && h.skipped_rules.length > 0 && (
        <div className="pill warning" style={{ marginBottom: 12 }}>
          {t("Dictionary data is missing on the server, so {n} checks were skipped.", { n: h.skipped_rules.length })}
        </div>
      )}

      <div className="grid2" style={{ gridTemplateColumns: "300px minmax(0,1fr)" }}>
        <aside className="panel stack">
          <b>{t("By check")}</b>
          <div className="bars">
            {byRule.map(([code, n]) => {
              const r = ruleMap.get(code);
              return (
                <div key={code} className="bar">
                  <button onClick={() => setRule(rule === code ? "" : code)} aria-pressed={rule === code} title={r?.description}>
                    <span className="label" style={{ fontWeight: rule === code ? 700 : 400 }}>
                      {r ? t(r.title) : code}
                    </span>
                    <div className="track">
                      <div className="fill" style={{ width: `${(n / max) * 100}%`, background: COLORS[r?.severity ?? "info"] }} />
                    </div>
                  </button>
                  <span className="faint" style={{ textAlign: "right" }}>
                    {n}
                  </span>
                </div>
              );
            })}
            {!byRule.length && <span className="faint">{t("Nothing to report.")}</span>}
          </div>
          {h && h.suppressed > 0 && <span className="faint">{t("{n} findings marked as intended are hidden.", { n: h.suppressed })}</span>}
        </aside>

        <div>
          {rule && ruleMap.get(rule) && (
            <div className="panel" style={{ marginBottom: 12 }}>
              <b>{t(ruleMap.get(rule)!.title)}</b>
              <p className="muted" style={{ margin: "4px 0 0" }}>
                {t(ruleMap.get(rule)!.description)}
              </p>
            </div>
          )}
          {safe.length > 0 && (
            <div className="panel row" style={{ marginBottom: 12 }}>
              <span style={{ flex: 1 }}>
                <b>{t("{n} problems can be fixed automatically.", { n: safe.length })}</b>{" "}
                <span className="muted">{t("A reviewer checks the proposal before anything changes.")}</span>
              </span>
              <button className="btn primary" disabled={autofix.isPending} onClick={() => autofix.mutate()}>
                {t("Create proposal")}
              </button>
            </div>
          )}
          <div className="row" style={{ marginBottom: 10 }}>
            {(["", "error", "warning", "info"] as const).map((s) => (
              <button key={s} className={`btn small ${severity === s ? "primary" : ""}`} onClick={() => setSeverity(s)}>
                {s ? t(s) : t("All")}
              </button>
            ))}
            <span style={{ flex: 1 }} />
            {fixable.length > 0 && (
              <button
                className="btn small"
                onClick={() => setSelected(selected.size ? new Set() : new Set(fixable.slice(0, 2000).map((f) => f.id)))}
              >
                {selected.size ? t("Clear selection") : t("Select all fixable ({n})", { n: fixable.length })}
              </button>
            )}
          </div>
          {!findings.length ? (
            <Empty>{t("No findings here.")}</Empty>
          ) : (
            <div className="panel flush">
              {findings.slice(0, SHOW).map((f) => (
                <FindingRow
                  key={`${f.id}${f.entity_id}`}
                  finding={f}
                  selectable
                  selected={selected.has(f.id)}
                  onToggle={() => {
                    const next = new Set(selected);
                    if (next.has(f.id)) next.delete(f.id);
                    else next.add(f.id);
                    setSelected(next);
                  }}
                  actions={
                    isReviewer && (
                      <button className="btn small ghost" onClick={() => suppress.mutate(f.id)} title={t("Mark as intended")}>
                        {t("It's fine")}
                      </button>
                    )
                  }
                />
              ))}
              {findings.length > SHOW && <div className="faint" style={{ padding: 14 }}>{t("Showing {a} of {b}. Narrow down by check or severity.", { a: SHOW, b: findings.length })}</div>}
            </div>
          )}
          {selected.size > 0 && (
            <div className="bulk">
              <b>{t("{n} fixes selected", { n: selected.size })}</b>
              <div className="row">
                <button className="btn primary" disabled={fix.isPending} onClick={() => fix.mutate()}>
                  {t("Propose these fixes")}
                </button>
                <button className="btn ghost" onClick={() => setSelected(new Set())}>
                  {t("Clear")}
                </button>
              </div>
            </div>
          )}
          <ErrorBox error={fix.error ?? autofix.error ?? suppress.error} />
        </div>
      </div>
    </>
  );
}
