// Edit exactly the words a few Data health findings are about — the word itself and the
// related ones (the other copy of a duplicate, the words sharing a meaning) — in one place.
import { useMemo } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { get, query } from "../api/client";
import type { Entity, Finding, Health, Meta, Rule, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { WordEditor, wordHome } from "../components/editor";
import { FindingList, FindingRow } from "../components/findings";
import { ProposePanel, useWordDraft, type StoredWord } from "../components/wordlist";
import { Empty, ErrorBox, Loading, Ruby, useToast } from "../components/ui";

/** Most findings one editing session takes; keeps the URL and the page manageable. */
export const MAX_EDIT = 100;
const CHUNK = 100;

type Loaded = Entity & { proposal: number | null };

export function fixFindingsUrl(ids: Iterable<string>): string {
  return `/health/edit?f=${[...ids].slice(0, MAX_EDIT).join(",")}`;
}

/** Entities a finding is about: its own plus the related ones, in order, without repeats. */
export function involvedIds(findings: Finding[]): string[] {
  return [...new Set(findings.flatMap((f) => [f.entity_id, ...f.related]))];
}

async function loadEntities(ids: string[]): Promise<Loaded[]> {
  const out: Loaded[] = [];
  for (let i = 0; i < ids.length; i += CHUNK) {
    const page = await get<{ items: Loaded[] }>(`/entities${query({ ids: ids.slice(i, i + CHUNK) })}`);
    out.push(...page.items);
  }
  return out;
}

export function FixFindingsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const back = `/health${(location.state as { from?: string } | null)?.from ?? ""}`;

  const wanted = useMemo(() => new Set((params.get("f") ?? "").split(",").filter(Boolean)), [params]);
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/checks/health") });
  const rules = useQuery({ queryKey: ["rules"], queryFn: () => get<Rule[]>("/checks/rules"), staleTime: Infinity });
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });

  const chosen = useMemo(() => (health.data?.findings ?? []).filter((f) => wanted.has(f.id)), [health.data, wanted]);
  const ids = useMemo(() => involvedIds(chosen), [chosen]);
  const entities = useQuery({
    queryKey: ["entities", "ids", ids],
    queryFn: () => loadEntities(ids),
    enabled: ids.length > 0,
  });

  const words = useMemo<StoredWord[] | undefined>(
    () => entities.data?.filter((e) => e.type === "vocab").map((e) => ({ id: e.id, data: e.data as unknown as VocabData })),
    [entities.data],
  );
  const others = (entities.data ?? []).filter((e) => e.type === "kanji" || e.type === "collection");
  const pending = new Map((entities.data ?? []).map((e) => [e.id, e.proposal]));
  const { rows, update, changes, introduced, resolved } = useWordDraft(words);
  const resolvedIds = new Set(resolved.map((f) => f.id));

  const ruleTitle = (code: string) => {
    const r = rules.data?.find((x) => x.code === code);
    return r ? t(r.title) : code;
  };
  const defaultTitle = useMemo(() => {
    if (!chosen.length) return "";
    const ruleNames = [...new Set(chosen.map((f) => f.rule))].map(ruleTitle).join(", ");
    const keys = [...new Set(chosen.map((f) => f.key))];
    return `${t("Fix")}: ${ruleNames} (${keys.slice(0, 5).join(", ")}${keys.length > 5 ? ", …" : ""})`;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chosen, rules.data]);

  if (health.isLoading || entities.isLoading) return <Loading />;

  const changed = new Set(changes.map((c) => c.entity_id));

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Edit findings")}</h1>
          <p className="lede">
            {t("The words these findings are about, together with the related ones. Edit or remove them and propose everything as one change.")}{" "}
            <Link to={back}>{t("Back to Data health")}</Link>
          </p>
        </div>
      </div>
      <ErrorBox error={health.error ?? entities.error} />

      {!chosen.length ? (
        <Empty>{t("These findings are gone. They were fixed or marked as intended.")}</Empty>
      ) : (
        <div className="grid2">
          <div className="stack">
            <section className="panel flush">
              {chosen.map((f) => (
                <FindingRow key={`${f.id}${f.entity_id}`} finding={f} tone={resolvedIds.has(f.id) ? "resolved" : undefined} />
              ))}
            </section>

            {others.length > 0 && (
              <section className="panel stack">
                <b>{t("Also involved")}</b>
                <span className="faint">{t("Kanji and orderings are edited on their own pages.")}</span>
                <div className="row">
                  {others.map((e) => (
                    <Link
                      key={e.id}
                      className="btn small"
                      to={e.type === "kanji" ? `/kanji/${encodeURIComponent(e.key)}?edit=1` : `/orderings/${e.id}`}
                    >
                      {e.key}
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {rows.length > 0 ? (
              <section className="panel stack">
                <h3 style={{ margin: 0 }}>{t("{n} words", { n: rows.length })}</h3>
                {rows.map((row) => {
                  const stored = words?.find((w) => w.id === row.id);
                  const home = wordHome(stored?.data);
                  const proposal = pending.get(row.id);
                  return (
                    <div key={row.id} id={row.id} className="stack" style={{ gap: 4 }}>
                      <div className="row">
                        <b>
                          <Ruby text={stored?.data.tango || "—"} />
                        </b>
                        {home ? (
                          <Link className="pill" lang="ja" to={`/kanji/${encodeURIComponent(home)}#${row.id}`} title={t("Listed under this kanji")}>
                            {home}
                          </Link>
                        ) : (
                          <Link className="pill" to={`/kana#${row.id}`}>
                            {t("Kana words")}
                          </Link>
                        )}
                        {changed.has(row.id) && <span className="pill indigo">{row.removed ? "−" : "~"}</span>}
                        {proposal != null && (
                          <Link className="pill warning" to={`/proposals/${proposal}`}>
                            {t("in proposal #{id}", { id: proposal })}
                          </Link>
                        )}
                      </div>
                      <WordEditor
                        row={row}
                        index={0}
                        count={1}
                        meta={meta.data}
                        issues={introduced.filter((f) => f.entity_id === row.id)}
                        onChange={update}
                        removable
                        homeField
                        home={home}
                      />
                    </div>
                  );
                })}
              </section>
            ) : (
              !others.length && <Empty>{t("No words to edit for these findings.")}</Empty>
            )}
          </div>

          <aside className="stack sticky">
            <ProposePanel
              changes={changes}
              defaultTitle={defaultTitle}
              onSaved={({ proposal, merge }) => {
                toast(merge ? t("Merged.") : t("Proposal #{id} opened. A reviewer will look at it.", { id: proposal.id }));
                for (const key of ["health", "kana", "kanji", "entities", "proposals"]) client.invalidateQueries({ queryKey: [key] });
                navigate(back);
              }}
            />
            {introduced.length > 0 && (
              <section className="panel stack">
                <b>{t("New problems")}</b>
                <FindingList findings={introduced} />
              </section>
            )}
          </aside>
        </div>
      )}
    </>
  );
}
