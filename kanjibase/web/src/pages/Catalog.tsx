import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { Catalog, DownloadLinks } from "../api/types";
import { useI18n } from "../i18n";
import { Cell, Empty, ErrorBox, Loading, useToast } from "../components/ui";

const ORDER = ["anki", "anki-advanced", "pdf", "html", "json", "lively"];

function Downloads({ collectionId, lesson, links }: { collectionId: string; lesson?: string; links: DownloadLinks }) {
  const { t } = useI18n();
  const toast = useToast();
  const [showLinks, setShowLinks] = useState(false);
  const labels: Record<string, string> = {
    anki: "Anki",
    "anki-advanced": t("Anki advanced"),
    pdf: "PDF",
    html: t("Web pages"),
    json: t("App"),
    lively: "LivelyKanji",
  };
  const ready = ORDER.filter((f) => links[f]);
  const copy = async (url: string) => {
    await navigator.clipboard.writeText(url);
    toast(t("Link copied."));
  };
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row" style={{ gap: 4, flexWrap: "wrap" }}>
        {ready.map((f) => (
          // Web pages open in place; everything else is a file to keep.
          <a key={f} className="btn small" href={links[f]} {...(f === "html" ? { target: "_blank", rel: "noreferrer" } : { download: true })}>
            {labels[f]}
          </a>
        ))}
        {ready.length > 0 && (
          <button className="btn small ghost" aria-expanded={showLinks} onClick={() => setShowLinks(!showLinks)}>
            {t("Links")}
          </button>
        )}
        <Link className="btn small ghost" to={`/build?ordering=${collectionId}${lesson ? `&section=${lesson}` : ""}`}>
          {t("Customise")}
        </Link>
      </div>
      {showLinks &&
        ready.map((f) => {
          const url = window.location.origin + links[f];
          return (
            <div key={f} className="row" style={{ gap: 4 }}>
              <code className="faint" style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{url}</code>
              <button className="btn small ghost" aria-label={`${t("Copy link")}: ${labels[f]}`} onClick={() => void copy(url)}>
                {t("Copy link")}
              </button>
            </div>
          );
        })}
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
      {c?.publishing && <p className="faint">{t("New files are being prepared. The links below keep working and switch over when they are ready.")}</p>}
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
              <Downloads collectionId={col.id} links={col.downloads} />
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
                  <td style={{ width: 320 }}>
                    <Downloads collectionId={col.id} lesson={l.key} links={l.downloads} />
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
