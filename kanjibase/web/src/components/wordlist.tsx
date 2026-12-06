// A flat list of words edited together and proposed as one change set.
// Shared by the Kana words page and the "edit findings" page of Data health.
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { getGuestName, post, setGuestName } from "../api/client";
import type { ChangeInput, Delta, ProposalSummary, VocabData } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { same, useDebounced, type WordRow } from "./editor";
import { ErrorBox } from "./ui";

export interface StoredWord {
  id: string;
  data: VocabData;
}

/** Build the proposed changes from the edited list; words keep their stored order. */
export function computeWordChanges(words: StoredWord[], rows: WordRow[]): ChangeInput[] {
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

export const toRows = (words: StoredWord[]): WordRow[] =>
  words.map((w) => ({ id: w.id, isNew: false, removed: false, data: structuredClone(w.data) }));

/** Editable rows for `words`, their changes and the live check preview of those changes. */
export function useWordDraft(words: StoredWord[] | undefined) {
  const [rows, setRows] = useState<WordRow[]>([]);
  useEffect(() => {
    if (words) setRows(toRows(words));
  }, [words]);
  const changes = useMemo(() => computeWordChanges(words ?? [], rows), [words, rows]);
  const debounced = useDebounced(changes, 700);
  const preview = useQuery({
    queryKey: ["preview", debounced],
    queryFn: () => post<Delta>("/checks/preview", { changes: debounced }),
    enabled: debounced.length > 0,
    placeholderData: (prev) => prev,
  });
  // A stale preview must not claim fixes for edits that were since undone.
  const delta = debounced.length ? preview.data : undefined;
  const update = (next: WordRow) => setRows((all) => all.map((r) => (r.id === next.id ? next : r)));
  return { rows, setRows, update, changes, delta, introduced: delta?.introduced ?? [], resolved: delta?.resolved ?? [] };
}

/** Summary, guest name, merge toggle and the submit button for a list of word changes. */
export function ProposePanel({
  changes,
  defaultTitle = "",
  onSaved,
}: {
  changes: ChangeInput[];
  defaultTitle?: string;
  onSaved: (result: { proposal: ProposalSummary; merge: boolean }) => void;
}) {
  const { t } = useI18n();
  const { user, isReviewer } = useAuth();
  const [title, setTitle] = useState(defaultTitle);
  const [guestName, setGuest] = useState(getGuestName());
  const [mergeNow, setMergeNow] = useState(true);
  useEffect(() => setTitle(defaultTitle), [defaultTitle]);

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
    onSuccess: (result) => {
      setTitle(defaultTitle);
      onSaved(result);
    },
  });

  return (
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
  );
}
