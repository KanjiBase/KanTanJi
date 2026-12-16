import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post } from "../api/client";
import { Link } from "react-router-dom";
import type { LanguageCoverage, PublishingItem, PublishingProgress, PublishingStatus } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { languageName } from "../lib/languages";
import { ErrorBox, useToast } from "./ui";

export const formatSize = (bytes: number) =>
  bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} kB` : `${(bytes / 1_000_000).toFixed(1)} MB`;

const CHIP: Record<PublishingItem["state"], string> = {
  waiting: "",
  building: "warning",
  built: "add",
  reused: "indigo",
  kept: "warning",
  failed: "error",
  skipped: "",
};

const today = () => new Date().toISOString().slice(0, 10).replaceAll("-", ".");

function groups(items: PublishingItem[]) {
  const out: { name: string; items: PublishingItem[] }[] = [];
  for (const item of items) {
    const name = `${item.language ? `${item.language} · ` : ""}${item.section ?? item.ordering}`;
    const last = out[out.length - 1];
    if (last?.name === name) last.items.push(item);
    else out.push({ name, items: [item] });
  }
  return out;
}

function Checklist({ progress }: { progress: PublishingProgress }) {
  const { t } = useI18n();
  const states: Record<PublishingItem["state"], string> = {
    waiting: t("waiting"),
    building: t("building"),
    built: t("built"),
    reused: t("unchanged"),
    kept: t("failed, previous version kept"),
    failed: t("failed"),
    skipped: t("nothing to build"),
  };
  return (
    <table className="table" style={{ marginTop: 8 }}>
      <tbody>
        {groups(progress.items).map((group) => (
          <tr key={group.name}>
            <td style={{ width: "30%" }}>{group.name}</td>
            <td>
              <div className="row" style={{ gap: 4, flexWrap: "wrap" }}>
                {group.items.map((item) => (
                  <span key={item.format} className={`pill ${CHIP[item.state]}`} title={states[item.state]}>
                    {item.format}: {states[item.state]}
                    {item.seconds !== null && item.state !== "reused" && item.state !== "skipped" ? ` · ${Math.round(item.seconds)} s` : ""}
                  </span>
                ))}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Orderings left out of a language's downloads, and why: what translators can fill. */
function Unpublished({ coverage, threshold }: { coverage: LanguageCoverage[]; threshold: number }) {
  const { t, lang: ui } = useI18n();
  const missing = coverage.filter((c) => !c.published && c.reason !== "empty");
  if (!missing.length) return null;
  const why = (c: LanguageCoverage) =>
    c.reason === "name"
      ? t("the ordering has no name in this language")
      : t("{percent} % translated, {threshold} % needed", { percent: c.percent, threshold });
  return (
    <div style={{ marginTop: 10 }}>
      <b>{t("Not published in every language")}</b>
      <ul className="faint" style={{ margin: "4px 0 0" }}>
        {missing.map((c) => (
          <li key={`${c.language}:${c.id}`}>
            {languageName(c.language, ui)}: {c.name} – {why(c)}.{" "}
            <Link to={`/translations?lang=${c.language}&collection=${c.id}`}>{t("Translate")}</Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** State of the ready-made files; reviewers can rebuild them, admins release. */
export function PublishingPanel() {
  const { t } = useI18n();
  const { isReviewer, isAdmin } = useAuth();
  const toast = useToast();
  const client = useQueryClient();
  const [tag, setTag] = useState(today);
  const [details, setDetails] = useState(false);
  const status = useQuery({
    queryKey: ["publishing"],
    queryFn: () => get<PublishingStatus>("/publishing"),
    refetchInterval: (query) => (query.state.data?.build ? 3000 : isReviewer ? 30000 : false),
  });
  const data = status.data;
  const building = !!data?.build;

  // A finished build changes the links, so the page below must reload them.
  const wasBuilding = useRef(false);
  useEffect(() => {
    if (wasBuilding.current && !building) void client.invalidateQueries({ queryKey: ["catalog"] });
    wasBuilding.current = building;
  }, [building, client]);

  const refresh = () => client.invalidateQueries({ queryKey: ["publishing"] });
  const build = useMutation({
    mutationFn: (force: boolean) => post<PublishingStatus>("/publishing/build", { force }),
    onSuccess: () => {
      toast(t("Build requested."));
      void refresh();
    },
  });
  const release = useMutation({
    mutationFn: async () => {
      await post("/releases", { tag });
      // Start now rather than at the next automatic check.
      await post("/publishing/build", { force: false }).catch(() => undefined);
    },
    onSuccess: () => {
      toast(t("Release {tag} created.", { tag }));
      void refresh();
      void client.invalidateQueries({ queryKey: ["catalog"] });
    },
  });

  if (!data) return null;
  const progress = data.build?.progress;
  const count = progress?.total ? t("Preparing new files: {n} of {m}.", { n: progress.done, m: progress.total }) : t("Preparing new files.");
  const stale = !building && data.current?.revision_id !== data.revision_id;

  if (!isReviewer) {
    if (!building && !stale) return null;
    return <p className="faint">{building ? count : t("New files will be prepared shortly.")} {data.current && t("The links below keep working until then.")}</p>;
  }

  const shown = progress?.items.length ? progress : data.current?.progress;
  return (
    <section className="panel" style={{ marginBottom: 18 }}>
      <div className="row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
        <div>
          <b>{t("File generation")}</b>
          {data.current ? (
            <div className="faint">
              {t("Links serve revision {r}, {size}, built {when}.", {
                r: data.current.revision_id,
                size: formatSize(data.current.size),
                when: data.current.finished_at ? new Date(data.current.finished_at).toLocaleString() : "–",
              })}
              {data.current.error_count > 0 && ` ${t("{n} files failed.", { n: data.current.error_count })}`}
              {!!data.current.stale_count && ` ${t("{n} of them still serve their previous version.", { n: data.current.stale_count })}`}
            </div>
          ) : (
            <div className="faint">{t("Nothing has been built yet.")}</div>
          )}
          {building && (
            <div>
              {count} {progress?.current && t("Now: {file}", { file: progress.current })}
            </div>
          )}
          {!data.enabled && <div className="faint">{t("Generation is switched off on this server.")}</div>}
        </div>
        <div className="row" style={{ gap: 4, flexWrap: "wrap" }}>
          <button className="btn primary small" disabled={building || !data.enabled || build.isPending} onClick={() => build.mutate(false)} title={t("Builds only what changed or failed.")}>
            {t("Generate now")}
          </button>
          <button
            className="btn small"
            disabled={building || !data.enabled || build.isPending}
            title={t("Builds every file again. This takes much longer.")}
            onClick={() => {
              if (window.confirm(t("Build every file again? This can take about 25 minutes. Links keep working meanwhile."))) build.mutate(true);
            }}
          >
            {t("Rebuild everything")}
          </button>
          {shown && (
            <button className="btn small ghost" aria-expanded={details} onClick={() => setDetails(!details)}>
              {t("Details")}
            </button>
          )}
        </div>
      </div>
      {isAdmin && (
        <div className="row" style={{ gap: 4, marginTop: 10, flexWrap: "wrap" }}>
          <input className="input" style={{ width: 140 }} value={tag} onChange={(e) => setTag(e.target.value)} aria-label={t("Release tag")} />
          <button
            className="btn small"
            disabled={!tag.trim() || release.isPending}
            onClick={() => {
              if (window.confirm(t("Release the current data as {tag}? Downloads will follow it, and KanTanJi app users get it too.", { tag }))) release.mutate();
            }}
          >
            {t("Create release")}
          </button>
          <span className="faint">{t("Merged changes reach downloads and the app only through a release.")}</span>
        </div>
      )}
      {data.current?.coverage && <Unpublished coverage={data.current.coverage} threshold={data.threshold} />}
      <ErrorBox error={build.error ?? release.error ?? status.error} />
      {details && shown && <Checklist progress={shown} />}
      {details && !!data.current?.errors?.length && (
        <ul className="faint">
          {data.current.errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
