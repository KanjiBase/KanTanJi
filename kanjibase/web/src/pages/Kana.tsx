import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, getGuestName, post, setGuestName } from "../api/client";
import type { ChangeInput, Delta, Meta, ProposalSummary, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { emptyWord, same, useDebounced, WordEditor, wordHome, type WordRow } from "../components/editor";
import { Empty, ErrorBox, Loading, useToast } from "../components/ui";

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

export function KanaPage() {
  const { t } = useI18n();
  const { user, isReviewer } = useAuth();
  const toast = useToast();
  const client = useQueryClient();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  const words = useQuery({ queryKey: ["kana"], queryFn: () => get<KanaWord[]>("/kana") });

  const [rows, setRows] = useState<WordRow[]>([]);
  const [title, setTitle] = useState("");
  const [guestName, setGuest] = useState(getGuestName());
  const [mergeNow, setMergeNow] = useState(true);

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
      client.invalidateQueries({ queryKey: ["kana"] });
      // A word anchored elsewhere now shows on that kanji's page.
      if (merge) client.invalidateQueries({ queryKey: ["kanji"] });
    },
  });

  if (words.isLoading) return <Loading />;

  const addWord = () => setRows([...rows, { id: crypto.randomUUID(), isNew: true, removed: false, data: emptyWord(null, rows.length) }]);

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
          {rows.map((row) => (
            <WordEditor
              key={row.id}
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
          ))}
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
