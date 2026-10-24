import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { get, post, query } from "../api/client";
import type { Catalog, Format, Job } from "../api/types";
import { useI18n } from "../i18n";
import { Cell, Empty, ErrorBox, Loading } from "../components/ui";
import { JobStatus } from "./Build";

const QUICK: Format[] = ["anki", "pdf", "json"];

function Downloads({ collectionId, lesson }: { collectionId: string; lesson?: string }) {
  const { t } = useI18n();
  const [jobId, setJobId] = useState<string | null>(null);
  const build = useMutation({
    mutationFn: (format: Format) => post<Job>(`/catalog/${collectionId}/build${query({ format, lesson })}`),
    onSuccess: (job) => setJobId(job.id),
  });
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row" style={{ gap: 4 }}>
        {QUICK.map((f) => (
          <button key={f} className="btn small" disabled={build.isPending} onClick={() => build.mutate(f)}>
            {{ anki: "Anki", pdf: "PDF", json: t("App") }[f as "anki" | "pdf" | "json"]}
          </button>
        ))}
        <Link className="btn small ghost" to={`/build?ordering=${collectionId}${lesson ? `&section=${lesson}` : ""}`}>
          {t("Customise")}
        </Link>
      </div>
      <ErrorBox error={build.error} />
      <JobStatus id={jobId} />
    </div>
  );
}

export function CatalogPage() {
  const { t } = useI18n();
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<Catalog>("/catalog") });
  if (catalog.isLoading) return <Loading />;
  const c = catalog.data;
  return (
    <>
      <h1>{t("Downloads")}</h1>
      <p className="lede">
        {t("Ready-made study material for each ordering and section: Anki decks, printable sheets and decks for the KanTanJi app.")}
        {c?.release && ` ${t("From release {tag}.", { tag: c.release })}`}
      </p>
      <ErrorBox error={catalog.error} />
      {!c?.collections.length && <Empty>{t("No published orderings yet.")}</Empty>}
      {c?.collections.map((col) => (
        <section key={col.id} className="panel" style={{ marginBottom: 18 }}>
          <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <h2 style={{ margin: 0 }}>{col.name}</h2>
              {col.description && <p className="muted" style={{ margin: "4px 0" }}>{col.description}</p>}
              <span className="faint">{t("{n} kanji in {m} sections", { n: col.kanji_count, m: col.lessons.length })}</span>
            </div>
            <div>
              <div className="faint" style={{ marginBottom: 4 }}>{t("Whole ordering")}</div>
              <Downloads collectionId={col.id} />
            </div>
          </div>
          <table className="table" style={{ marginTop: 12 }}>
            <tbody>
              {col.lessons.map((l) => (
                <tr key={l.key}>
                  <td style={{ width: "30%" }}>
                    <b>{l.name}</b>
                  </td>
                  <td>
                    <div className="lesson-strip" style={{ marginTop: 0 }}>
                      {l.kanji.map((k) => (
                        <Link key={k} to={`/kanji/${encodeURIComponent(k)}`} style={{ textDecoration: "none" }}>
                          <Cell char={k} size="xs" />
                        </Link>
                      ))}
                    </div>
                  </td>
                  <td style={{ width: 280 }}>
                    <Downloads collectionId={col.id} lesson={l.key} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
      {c && <p className="faint">{c.attribution}</p>}
    </>
  );
}
