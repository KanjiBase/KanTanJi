import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { Catalog, CatalogCollection, DownloadLinks } from "../api/types";
import { useI18n } from "../i18n";
import { Cell, Empty, ErrorBox, Loading, useToast } from "../components/ui";
import { PublishingPanel, formatSize } from "../components/publishing";
import { languageName, useContentLanguages } from "../lib/languages";

type Formats = Catalog["download_formats"];

function Downloads({
  collectionId,
  lesson,
  language,
  links,
  formats,
}: {
  collectionId: string;
  lesson?: string;
  language: string;
  links: DownloadLinks;
  formats: Formats;
}) {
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
        <Link className="btn small ghost" to={`/build?ordering=${collectionId}${lesson ? `&section=${lesson}` : ""}&language=${language}`}>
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

/** How far an ordering is translated into the catalogue's language, and where to help. */
function Coverage({ col, language, threshold }: { col: CatalogCollection; language: string; threshold: number }) {
  const { t, lang: ui } = useI18n();
  const name = languageName(language, ui);
  const help = (
    <Link to={`/translations?lang=${language}&collection=${col.id}`}>{t("Help translate it")}</Link>
  );
  const notice = { margin: "8px 0 0", padding: "6px 10px", borderRadius: 6, background: "var(--warn-bg)", color: "var(--warn)" };
  if (!col.name) {
    return (
      <p style={notice}>
        {t("Not available in {language} yet: the ordering has no name in it.", { language: name })} {help}
      </p>
    );
  }
  // Translated enough but not built yet: the publishing note above says so.
  if (col.coverage < threshold) {
    return (
      <p style={notice}>
        {t("Not available in {language} yet: {percent} % of its kanji and words are translated, {threshold} % are needed.", {
          language: name,
          percent: col.coverage,
          threshold,
        })}{" "}
        {help}
      </p>
    );
  }
  if (col.coverage < 100) {
    return (
      <p className="faint" style={{ margin: "4px 0 0" }}>
        {t("{percent} % translated into {language}; the rest is left out of the downloads.", { percent: col.coverage, language: name })} {help}
      </p>
    );
  }
  return null;
}

export function CatalogPage() {
  const { t, lang: ui } = useI18n();
  const [params, setParams] = useSearchParams();
  const { languages, primary } = useContentLanguages();
  const wanted = params.get("lang") ?? ui;
  const language = languages.includes(wanted) ? wanted : (primary ?? "");
  const catalog = useQuery({
    queryKey: ["catalog", language],
    queryFn: () => get<Catalog>(`/catalog?language=${encodeURIComponent(language)}`),
    enabled: !!language,
  });
  if (catalog.isLoading || !language) return <Loading />;
  const c = catalog.data;
  // What the server answered in, which is what the names and links below are in.
  const shown = c?.language ?? language;
  const missingName = t("no name in {language} yet", { language: languageName(shown, ui) });
  return (
    <>
      <h1>{t("Downloads")}</h1>
      <p className="lede">
        {t("Ready-made study material for each ordering and section: Anki decks, printable sheets and decks for the KanTanJi app.")}
        {c?.release && ` ${t("From release {tag}.", { tag: c.release })}`}
      </p>
      {languages.length > 1 && (
        <label className="field" style={{ maxWidth: 260 }}>
          <span>{t("Language of the downloads")}</span>
          <select className="input" value={language} onChange={(e) => setParams({ lang: e.target.value }, { replace: true })}>
            {languages.map((l) => (
              <option key={l} value={l}>
                {languageName(l, ui)}
              </option>
            ))}
          </select>
        </label>
      )}
      <PublishingPanel />
      <ErrorBox error={catalog.error} />
      {c && <Legend formats={c.download_formats} />}
      {!c?.collections.length && <Empty>{t("No published orderings yet.")}</Empty>}
      {c?.collections.map((col) => (
        <section key={col.id} className="panel" style={{ marginBottom: 18 }}>
          <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <h2 style={{ margin: 0 }}>
                {col.name ?? col.primary_name}
                {!col.name && <span className="faint" style={{ fontSize: "0.6em", fontWeight: 400 }}> ({missingName})</span>}
              </h2>
              {col.description && <p className="muted" style={{ margin: "4px 0" }}>{col.description}</p>}
              <span className="faint">{t("{n} kanji in {m} sections", { n: col.kanji_count, m: col.lessons.length })}</span>
              <Coverage col={col} language={shown} threshold={c.threshold} />
            </div>
            {col.published && (
              <div>
                <div className="faint" style={{ marginBottom: 4 }}>{t("Whole ordering")}</div>
                <Downloads collectionId={col.id} language={shown} links={col.downloads} formats={c.download_formats} />
              </div>
            )}
          </div>
          <table className="table catalog-lessons" style={{ marginTop: 12 }}>
            <tbody>
              {col.lessons.map((l) => (
                <tr key={l.key}>
                  <td className="name">
                    {l.name ? <b>{l.name}</b> : <span className="faint">{missingName}</span>}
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
                    {col.published && (
                      <Downloads collectionId={col.id} lesson={l.key} language={shown} links={l.downloads} formats={c.download_formats} />
                    )}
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
