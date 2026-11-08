import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get, query } from "../api/client";
import type { CollectionData, Entity, Health, KanjiData, Page, Severity, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { Empty, ErrorBox, Loading, Ruby } from "../components/ui";

const RANK: Record<Severity, number> = { error: 0, warning: 1, info: 2 };
/** Words shown under a search; the rest are reached through their kanji. */
const WORD_LIMIT = 50;

export function useHealthByKanji() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/checks/health") });
  return useMemo(() => {
    const worst = new Map<string, { severity: Severity; count: number }>();
    for (const f of health.data?.findings ?? []) {
      const char = f.kanji ?? (f.entity_type === "kanji" ? f.key : null);
      if (!char) continue;
      const current = worst.get(char);
      if (!current) worst.set(char, { severity: f.severity, count: 1 });
      else {
        current.count++;
        if (RANK[f.severity] < RANK[current.severity]) current.severity = f.severity;
      }
    }
    return worst;
  }, [health.data]);
}

export function BrowsePage() {
  const { t, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  const q = params.get("q") ?? "";
  const collectionId = params.get("ordering") ?? "";
  const lessonKey = params.get("section") ?? "";
  const onlyIssues = params.get("issues") === "1";

  const collections = useQuery({
    queryKey: ["entities", "collection"],
    queryFn: () => get<Page<Entity<CollectionData>>>(`/entities${query({ type: "collection", limit: 1000 })}`),
  });
  const course = collections.data?.items.find((c) => c.id === collectionId);
  const keys = useMemo(() => {
    if (!course) return undefined;
    const lessons = lessonKey ? course.data.lessons.filter((l) => l.key === lessonKey) : course.data.lessons;
    return [...new Set(lessons.flatMap((l) => l.kanji))];
  }, [course, lessonKey]);

  const kanji = useQuery({
    queryKey: ["entities", "kanji", q],
    queryFn: () => get<Page<Entity<KanjiData>>>(`/entities${query({ type: "kanji", q, limit: 1000 })}`),
  });
  const words = useQuery({
    queryKey: ["entities", "vocab", q],
    queryFn: () => get<Page<Entity<VocabData>>>(`/entities${query({ type: "vocab", q, limit: WORD_LIMIT })}`),
    enabled: !!q,
  });
  const issues = useHealthByKanji();

  const shown = useMemo(() => {
    let items = kanji.data?.items ?? [];
    if (keys) {
      const order = new Map(keys.map((k, i) => [k, i]));
      items = items.filter((k) => order.has(k.key)).sort((a, b) => order.get(a.key)! - order.get(b.key)!);
    }
    if (onlyIssues) items = items.filter((k) => issues.has(k.key));
    return items;
  }, [kanji.data, keys, onlyIssues, issues]);

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key === "ordering") next.delete("section");
    setParams(next, { replace: true });
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Kanji")}</h1>
          <p className="lede">{t("Every kanji with its readings and words. Open one to see it in full or to propose a change.")}</p>
        </div>
        <Link to="/kanji/new" className="btn primary">
          {t("Add a kanji")}
        </Link>
      </div>

      <div className="panel" style={{ marginBottom: 16 }}>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            set("q", text.trim());
          }}
        >
          <input
            className="input"
            style={{ flex: "2 1 220px", width: "auto" }}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t("Search a kanji, word, reading (also romaji) or meaning")}
            aria-label={t("Search")}
          />
          <select className="select" style={{ flex: "1 1 160px", width: "auto" }} value={collectionId} onChange={(e) => set("ordering", e.target.value)} aria-label={t("Ordering")}>
            <option value="">{t("All orderings")}</option>
            {collections.data?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.data.name}
              </option>
            ))}
          </select>
          {course && (
            <select className="select" style={{ flex: "1 1 140px", width: "auto" }} value={lessonKey} onChange={(e) => set("section", e.target.value)} aria-label={t("Section")}>
              <option value="">{t("All sections")}</option>
              {[...course.data.lessons].sort((a, b) => a.order - b.order).map((l) => (
                <option key={l.key} value={l.key}>
                  {l.name}
                </option>
              ))}
            </select>
          )}
          <label className="check">
            <input type="checkbox" checked={onlyIssues} onChange={(e) => set("issues", e.target.checked ? "1" : "")} />
            {t("Only with issues")}
          </label>
          <button className="btn">{t("Search")}</button>
        </form>
      </div>

      <ErrorBox error={kanji.error} />
      {kanji.isLoading ? (
        <Loading />
      ) : !shown.length ? (
        <Empty>
          {q || keys || onlyIssues ? t("No kanji match these filters.") : t("No kanji yet. Import your sheets or add the first kanji.")}
        </Empty>
      ) : (
        <>
          <p className="faint">{t("{n} kanji", { n: shown.length })}</p>
          <div className="sheet-grid">
            {shown.map((k) => {
              const issue = issues.get(k.key);
              const meaning = k.data.meaning[lang] ?? Object.values(k.data.meaning)[0] ?? "";
              return (
                <Link key={k.id} to={`/kanji/${encodeURIComponent(k.key)}`} title={meaning}>
                  {issue && <span className={`dot ${issue.severity} flag`} title={t("{n} issues", { n: issue.count })} />}
                  <span className="g" lang="ja">
                    {k.key}
                  </span>
                  <span className="m">{meaning || "—"}</span>
                </Link>
              );
            })}
          </div>
        </>
      )}

      {q && !!words.data?.items.length && (
        <>
          <h2>{t("Words")}</h2>
          <p className="faint">
            {words.data.total > words.data.items.length
              ? t("{shown} of {n} words", { shown: words.data.items.length, n: words.data.total })
              : t("{n} words", { n: words.data.total })}
          </p>
          <div className="panel flush scroll-x">
            <table className="words">
              <tbody>
                {words.data.items.map((w) => {
                  const home = w.data.kanji ?? w.data.anchor;
                  return (
                    <tr key={w.id}>
                      <td className="w">
                        <Link to={home ? `/kanji/${encodeURIComponent(home)}#${w.id}` : "/kana"}>
                          <Ruby text={w.data.tango} />
                        </Link>
                      </td>
                      <td>
                        <div>{w.data.meaning[lang] ?? Object.values(w.data.meaning)[0]}</div>
                        <div className="faint" lang="ja">
                          {home ?? t("Without kanji")}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
