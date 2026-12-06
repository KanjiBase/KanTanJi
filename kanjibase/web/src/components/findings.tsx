import { Link } from "react-router-dom";
import type { Finding } from "../api/types";
import { useT } from "../i18n";

export function entityLink(f: Pick<Finding, "entity_type" | "key" | "entity_id">): string | null {
  if (f.entity_type === "kanji") return `/kanji/${encodeURIComponent(f.key)}`;
  if (f.entity_type === "vocab") return `/entity/${f.entity_id}`;
  if (f.entity_type === "collection") return `/orderings/${f.entity_id}`;
  return null;
}

export function FindingRow({
  finding,
  selectable,
  selected,
  onToggle,
  canSelect,
  actions,
  tone,
}: {
  finding: Finding;
  selectable?: boolean;
  /** Whether the checkbox is enabled; by default only for findings with a fix not yet proposed. */
  canSelect?: boolean;
  selected?: boolean;
  onToggle?: () => void;
  actions?: React.ReactNode;
  tone?: "resolved";
}) {
  const t = useT();
  const link = entityLink(finding);
  return (
    <div className="finding" style={tone === "resolved" ? { opacity: 0.75 } : undefined}>
      {selectable ? (
        <input
          type="checkbox"
          checked={selected}
          onChange={onToggle}
          disabled={!(canSelect ?? (!!finding.fix && finding.proposal == null))}
          aria-label={t("Select")}
          title={finding.fix ? finding.fix.label : t("No automatic fix")}
          style={{ marginTop: 5 }}
        />
      ) : (
        <span className={`dot ${tone === "resolved" ? "" : finding.severity}`} style={{ marginTop: 8, background: tone === "resolved" ? "var(--add)" : undefined }} />
      )}
      <div className="what">
        <div>
          {link ? <Link to={link}><b>{finding.key}</b></Link> : <b>{finding.key}</b>} {tone === "resolved" ? <s>{finding.message}</s> : finding.message}
        </div>
        <div className="rule">
          {finding.rule}
          {finding.fix && <> · {t("Fix")}: {finding.fix.label}</>}
          {finding.fix && !finding.fix.safe && <> · {t("check before applying")}</>}
          {finding.proposal != null && (
            <> · <Link to={`/proposals/${finding.proposal}`}>{t("in proposal #{id}", { id: finding.proposal })}</Link></>
          )}
        </div>
      </div>
      <div className="row">{actions}</div>
    </div>
  );
}

export function FindingList({ findings, empty, tone }: { findings: Finding[]; empty?: string; tone?: "resolved" }) {
  const t = useT();
  if (!findings.length) return <div className="faint" style={{ padding: "10px 14px" }}>{empty ?? t("Nothing here.")}</div>;
  return (
    <div>
      {findings.map((f) => (
        <FindingRow key={`${f.id}-${f.entity_id}`} finding={f} tone={tone} />
      ))}
    </div>
  );
}
