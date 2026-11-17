import { Fragment, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, getGuestName, post, query, setGuestName } from "../api/client";
import type { ChangeInput, Delta, Entity, Meta, Page, ProposalSummary, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { emptyWord, same, useDebounced, WordEditor, wordHome, type WordRow } from "../components/editor";
import { Empty, ErrorBox, LabelChip, Loading, Ruby, useToast } from "../components/ui";

interface KanaWord {
  id: string;
  data: VocabData;
}

/** Build the proposed changes from the edited list; words keep their stored order. */
export function computeKanaChanges(words: KanaWord[], rows: WordRow[]): ChangeInput[] {
  const changes: ChangeInput[] = [];
  const byId = new Map(words.map((w) => [w.id, w]));
  for (const row of rows) {
    if (row.removed) {
      if (!row.isNew) changes.push({ op: "delete", entity_type: "vocab", entity_id: row.id });
      continue;
    }
    if (!row.data.tango.trim()) continue;
    const data = row.data as unknown as Record<string, unknown>;
    const before = byId.get(row.id);
    if (row.isNew || !before) changes.push({ op: "create", entity_type: "vocab", entity_id: row.id, data });
    else if (!same(before.data, row.data)) changes.push({ op: "update", entity_type: "vocab", entity_id: row.id, data });
  }
  return changes;
}

/** Plain-text match on the spelling (furigana markup dropped) and every meaning. */
function matches(data: VocabData, needle: string): boolean {
  const plain = data.tango.replace(/[<>]/g, "").toLowerCase();
  return plain.includes(needle) || Object.values(data.meaning).some((m) => m.toLowerCase().includes(needle));
}

export function KanaPage() {
  const { t, lang } = useI18n();
  const { user, isReviewer } = useAuth();
  const toast = useToast();
  const client = useQueryClient();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  const words = useQuery({ queryKey: ["kana"], queryFn: () => get<KanaWord[]>("/kana") });

  const [rows, setRows] = useState<WordRow[]>([]);
  const [title, setTitle] = useState("");
  const [guestName, setGuest] = useState(getGuestName());
  const [mergeNow, setMergeNow] = useState(true);
  const [text, setText] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set());
  const q = useDebounced(text.trim(), 300);
  // The server search also matches readings typed in romaji.
  const found = useQuery({
    queryKey: ["entities", "vocab", q],
    queryFn: () => get<Page<Entity<VocabData>>>(`/entities${query({ type: "vocab", q, limit: 1000 })}`),
    enabled: !!q,
  });

  useEffect(() => {
    if (words.data) setRows(words.data.map((w) => ({ id: w.id, isNew: false, removed: false, data: structuredClone(w.data) })));
  }, [words.data]);

  const changes = useMemo(() => computeKanaChanges(words.data ?? [], rows), [words.data, rows]);

  const debounced = useDebounced(changes, 700);
  const preview = useQuery({
    queryKey: ["preview", debounced],
    queryFn: () => post<Delta>("/checks/preview", { changes: debounced }),
    enabled: debounced.length > 0,
    placeholderData: (prev) => prev,
  });
  const introduced = preview.data?.introduced ?? [];

  const submit = useMutation({
    mutationFn: async (merge: boolean) => {
      if (!user) setGuestName(guestName);
      const proposal = await post<ProposalSummary>("/proposals", {
        title,
        description: "",
        changes,
        author_name: user ? undefined : guestName || undefined,
      });
      if (merge) await post(`/proposals/${proposal.id}/merge`, {});
      return { proposal, merge };
    },
    onSuccess: ({ proposal, merge }) => {
      toast(merge ? t("Merged.") : t("Proposal #{id} opened. A reviewer will look at it.", { id: proposal.id }));
      setTitle("");
      setOpen(new Set());
      client.invalidateQueries({ queryKey: ["kana"] });
      // A word anchored elsewhere now shows on that kanji's page.
      if (merge) client.invalidateQueries({ queryKey: ["kanji"] });
    },
  });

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
                                onChange={(next) => setRows(rows.map((r) => (r.id === row.id ? next : r)))}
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
          <section className="panel stack">
            <b>{t("Propose")}</b>
            <div className="row">
              <span className="pill add">+{changes.filter((c) => c.op === "create").length}</span>
              <span className="pill indigo">~{changes.filter((c) => c.op === "update").length}</span>
              <span className="pill del">−{changes.filter((c) => c.op === "delete").length}</span>
              <span className="faint">{t("changes")}</span>
            </div>
            <label className="field">
              <span>{t("Summary")}</span>
              <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            {!user && (
              <label className="field">
                <span>{t("Your name (optional)")}</span>
                <input className="input" value={guestName} onChange={(e) => setGuest(e.target.value)} />
                <span className="hint">{t("You are not signed in. A reviewer will check your proposal before it is used.")}</span>
              </label>
            )}
            {isReviewer && (
              <label className="check">
                <input type="checkbox" checked={mergeNow} onChange={(e) => setMergeNow(e.target.checked)} />
                <span>{t("Merge right away")}</span>
              </label>
            )}
            <ErrorBox error={submit.error} />
            <div>
              <button className="btn primary" disabled={!changes.length || submit.isPending} onClick={() => submit.mutate(isReviewer && mergeNow)}>
                {isReviewer && mergeNow ? t("Propose and merge") : t("Propose changes")}
              </button>
            </div>
          </section>
        </aside>
      </div>
    </>
  );
}
