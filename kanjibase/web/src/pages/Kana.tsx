import { Fragment, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { get, query } from "../api/client";
import type { Entity, Meta, Page, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { emptyWord, useDebounced, WordEditor, wordHome } from "../components/editor";
import { computeWordChanges, ProposePanel, useWordDraft, type StoredWord } from "../components/wordlist";
import { Empty, ErrorBox, LabelChip, Loading, NoteList, Ruby, useToast } from "../components/ui";

/** Kept for existing callers; the logic lives with the shared word list. */
export const computeKanaChanges = computeWordChanges;

/** Plain-text match on the spelling (furigana markup dropped) and every meaning. */
function matches(data: VocabData, needle: string): boolean {
  const plain = data.tango.replace(/[<>]/g, "").toLowerCase();
  return plain.includes(needle) || Object.values(data.meaning).some((m) => m.toLowerCase().includes(needle));
}

export function KanaPage() {
  const { t, lang } = useI18n();
  const toast = useToast();
  const client = useQueryClient();
  const location = useLocation();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  const words = useQuery({ queryKey: ["kana"], queryFn: () => get<StoredWord[]>("/kana") });
  const { rows, setRows, update, changes, introduced } = useWordDraft(words.data);

  const [text, setText] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set());
  const q = useDebounced(text.trim(), 300);
  // The server search also matches readings typed in romaji.
  const found = useQuery({
    queryKey: ["entities", "vocab", q],
    queryFn: () => get<Page<Entity<VocabData>>>(`/entities${query({ type: "vocab", q, limit: 1000 })}`),
    enabled: !!q,
  });

  // `/kana#<id>` (a link to one word) opens that word and scrolls to it.
  useEffect(() => {
    const id = decodeURIComponent(location.hash.slice(1));
    if (!id || !rows.some((r) => r.id === id)) return;
    setOpen((o) => (o.has(id) ? o : new Set([...o, id])));
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: "center" }));
    // Only on arrival or once the words load, not on every edit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.hash, rows.length > 0]);

  if (words.isLoading) return <Loading />;

  const addWord = () => {
    const id = crypto.randomUUID();
    setRows([...rows, { id, isNew: true, removed: false, data: emptyWord(null, rows.length) }]);
    setOpen(new Set([...open, id]));
  };
  const toggle = (id: string) => {
    const next = new Set(open);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setOpen(next);
  };
  const changed = new Set(changes.map((c) => c.entity_id));
  const serverHits = new Set(found.data?.items.map((w) => w.id));
  const needle = q.toLowerCase();
  // Open and edited words stay listed so a search never hides pending work.
  const shown = rows.filter((r) => !needle || open.has(r.id) || changed.has(r.id) || matches(r.data, needle) || serverHits.has(r.id));

  return (
    <>
      <h1>{t("Kana words")}</h1>
      <p className="lede">
        {t("Words written without kanji. Give one an anchor kanji to teach it with that kanji, or leave it empty and gather all kana words when you")}{" "}
        <Link to="/build">{t("build a pack")}</Link>.
      </p>
      <ErrorBox error={words.error} />

      <div className="grid2">
        <section className="panel">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 style={{ margin: 0 }}>{t("Words")}</h3>
            <button type="button" className="btn small" onClick={addWord}>
              {t("Add a word")}
            </button>
          </div>
          <input
            className="input"
            style={{ margin: "10px 0" }}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t("Search a word, reading (also romaji) or meaning")}
            aria-label={t("Search")}
          />
          {!!rows.length && <p className="faint">{shown.length === rows.length ? t("{n} words", { n: rows.length }) : t("{shown} of {n} words", { shown: shown.length, n: rows.length })}</p>}
          {!!shown.length && (
            <div className="panel flush scroll-x">
              <table className="words">
                <tbody>
                  {shown.map((row) => {
                    const d = row.data;
                    const isOpen = open.has(row.id);
                    return (
                      <Fragment key={row.id}>
                        <tr id={row.id} className={row.removed ? "removed" : undefined}>
                          <td className="w">
                            <Ruby text={d.tango || "—"} />
                          </td>
                          <td>
                            <div>{d.meaning[lang] ?? Object.values(d.meaning)[0] ?? ""}</div>
                            <div>
                              {d.labels.map((l) => (
                                <LabelChip key={l} label={l} />
                              ))}
                              {d.anchor && (
                                <span className="faint" lang="ja">
                                  {t("Anchor")}: {d.anchor}
                                </span>
                              )}
                            </div>
                            {d.examples.map((ex, i) => (
                              <div key={i} className="faint example">
                                <Ruby text={ex.text} /> {ex.translation}
                              </div>
                            ))}
                            <NoteList notes={d.notes} className="faint word-notes" />
                          </td>
                          <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                            {changed.has(row.id) && <span className="pill indigo">{row.removed ? "−" : row.isNew ? "+" : "~"}</span>}{" "}
                            <button type="button" className={`btn small ${isOpen ? "" : "ghost"}`} aria-expanded={isOpen} onClick={() => toggle(row.id)}>
                              {isOpen ? t("Close") : t("Edit")}
                            </button>
                          </td>
                        </tr>
                        {isOpen && (
                          <tr>
                            <td colSpan={3}>
                              <WordEditor
                                row={row}
                                index={0}
                                count={1}
                                meta={meta.data}
                                issues={introduced.filter((f) => f.entity_id === row.id)}
                                onChange={update}
                                onMove={() => undefined}
                                homeField
                                home={wordHome(words.data?.find((w) => w.id === row.id)?.data)}
                              />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {!!rows.length && !shown.length && <Empty>{t("No words match this search.")}</Empty>}
          {!rows.length && <Empty>{t("No words yet.")}</Empty>}
        </section>

        <aside className="stack sticky">
          <ProposePanel
            changes={changes}
            onSaved={({ proposal, merge }) => {
              toast(merge ? t("Merged.") : t("Proposal #{id} opened. A reviewer will look at it.", { id: proposal.id }));
              setOpen(new Set());
              client.invalidateQueries({ queryKey: ["kana"] });
              // A word anchored elsewhere now shows on that kanji's page.
              if (merge) client.invalidateQueries({ queryKey: ["kanji"] });
            }}
          />
        </aside>
      </div>
    </>
  );
}
