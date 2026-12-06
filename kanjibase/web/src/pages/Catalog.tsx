import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { Catalog, DownloadLinks } from "../api/types";
import { useI18n } from "../i18n";
import { Cell, Empty, ErrorBox, Loading, useToast } from "../components/ui";
import { PublishingPanel, formatSize } from "../components/publishing";

type Formats = Catalog["download_formats"];

function Downloads({ collectionId, lesson, links, formats }: { collectionId: string; lesson?: string; links: DownloadLinks; formats: Formats }) {
  const { t } = useI18n();
  const toast = useToast();
  const [showLinks, setShowLinks] = useState(false);
  const labels = Object.fromEntries(formats.map((f) => [f.key, t(f.title)]));
  const ready = formats.map((f) => f.key).filter((f) => links[f]);
  const copy = async (url: string) => {
    await navigator.clipboard.writeText(url);
    toast(t("Link copied."));
  };
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row" style={{ gap: 4, flexWrap: "wrap" }}>
        {ready.map((f) => (
          // Web pages open in place; everything else is a file to keep.
          <a key={f} className="btn small" href={links[f].url} title={t(formats.find((x) => x.key === f)!.description)} {...(f === "html" ? { target: "_blank", rel: "noreferrer" } : { download: true })}>
            {labels[f]} <span className="faint">{formatSize(links[f].size)}</span>
          </a>
        ))}
        {ready.length > 0 && (
          <button className="btn small ghost" aria-expanded={showLinks} onClick={() => setShowLinks(!showLinks)}>
            {t("Links")}
          </button>
        )}
        <Link className="btn small ghost" to={`/build?ordering=${collectionId}${lesson ? `&section=${lesson}` : ""}`}>
          {t("Custom pack…")}
        </Link>
      </div>
      {showLinks &&
        ready.map((f) => {
          const url = window.location.origin + links[f].url;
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

function Legend({ formats }: { formats: Formats }) {
  const { t } = useI18n();
  return (
    <section className="panel" style={{ marginBottom: 18 }}>
      <b>{t("What each download contains")}</b>
      <dl style={{ margin: "8px 0 0" }}>
        {formats.map((f) => (
          <div key={f.key} className="row" style={{ alignItems: "baseline", gap: 8, marginBottom: 4 }}>
            <dt style={{ minWidth: 130, fontWeight: 600 }}>{t(f.title)}</dt>
            <dd className="muted" style={{ margin: 0, flex: 1, minWidth: 0 }}>{t(f.description)}</dd>
          </div>
        ))}
      </dl>
    </section>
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
      <PublishingPanel />
      <ErrorBox error={catalog.error} />
      {c && <Legend formats={c.download_formats} />}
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
              <Downloads collectionId={col.id} links={col.downloads} formats={c.download_formats} />
            </div>
          </div>
          <table className="table catalog-lessons" style={{ marginTop: 12 }}>
            <tbody>
              {col.lessons.map((l) => (
                <tr key={l.key}>
                  <td className="name">
                    <b>{l.name}</b>
                    <div className="faint">{t("{n} kanji", { n: l.kanji.length })}</div>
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
                  <td className="files">
                    <Downloads collectionId={col.id} lesson={l.key} links={l.downloads} formats={c.download_formats} />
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
