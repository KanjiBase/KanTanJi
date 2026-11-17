import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import type { ImportPreview, ProposalSummary } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { docDiff } from "../lib/docdiff";
import { DocumentView, FieldDiffTable } from "../components/diff";
import { FindingList } from "../components/findings";
import { ErrorBox, Segmented, SeverityPills, useToast } from "../components/ui";

type Mode = "merge" | "mirror";

function form(files: File[], mode: Mode, title?: string): FormData {
  const data = new FormData();
  files.forEach((f) => data.append("files", f));
  data.append("mode", mode);
  if (title) data.append("title", title);
  return data;
}

export function ImportPage() {
  const { t } = useI18n();
  const { user, ready } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [files, setFiles] = useState<File[]>([]);
  const [mode, setMode] = useState<Mode>("merge");
  const [title, setTitle] = useState("");
  const [over, setOver] = useState(false);
  const [showIssues, setShowIssues] = useState(false);

  const preview = useMutation({
    mutationFn: () => api<ImportPreview>("/imports/preview", { method: "POST", body: form(files, mode) }),
  });
  const create = useMutation({
    mutationFn: () => api<ProposalSummary>("/imports", { method: "POST", body: form(files, mode, title) }),
    onSuccess: (p) => {
      toast(t("Proposal #{id} opened.", { id: p.id }));
      navigate(`/proposals/${p.id}`);
    },
  });

  if (ready && !user) return <Navigate to="/login?next=/import" replace />;

  const addFiles = (list: FileList | null) => {
    if (!list) return;
    setFiles([...files, ...Array.from(list)]);
    preview.reset();
  };
  const p = preview.data;
  const issues = p?.issues.filter((i) => i.severity !== "info") ?? [];

  return (
    <>
      <h1>{t("Import sheets")}</h1>
      <p className="lede">
        {t("Upload the KanTanJi sheets as CSV (or JSON rows). Nothing is changed right away: you see what would change and what the checks say, then open a proposal for review.")}
      </p>

      <div className="grid2">
        <div className="stack">
          <label
            className={`dropzone ${over ? "over" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              addFiles(e.dataTransfer.files);
            }}
          >
            <input type="file" multiple accept=".csv,.tsv,.txt,.json" style={{ display: "none" }} onChange={(e) => addFiles(e.target.files)} />
            <b>{t("Drop CSV files here or click to choose")}</b>
            <div className="faint">{t("In Google Sheets: File → Download → CSV, one file per sheet.")}</div>
          </label>
          {files.length > 0 && (
            <div className="panel">
              {files.map((f, i) => (
                <div key={i} className="row" style={{ justifyContent: "space-between" }}>
                  <span>{f.name}</span>
                  <button
                    className="btn small ghost danger"
                    onClick={() => {
                      setFiles(files.filter((_, j) => j !== i));
                      preview.reset();
                    }}
                  >
                    {t("Remove")}
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="panel stack">
            <Segmented<Mode>
              label={t("Mode")}
              value={mode}
              onChange={(m) => {
                setMode(m);
                preview.reset();
              }}
              options={[
                ["merge", t("Add and update")],
                ["mirror", t("Mirror the sheet")],
              ]}
            />
            <span className="faint">
              {mode === "merge"
                ? t("Entries in the sheet are added or updated. Nothing is deleted.")
                : t("Also removes words of imported kanji, kana words, kanji and orderings that the sheet no longer has.")}
            </span>
            <div>
              <button className="btn primary" disabled={!files.length || preview.isPending} onClick={() => preview.mutate()}>
                {preview.isPending ? t("Reading…") : t("Preview import")}
              </button>
            </div>
          </div>
          <details className="panel">
            <summary>{t("Sheet format")}</summary>
            <div className="stack" style={{ marginTop: 8 }}>
              <span>{t("Sheets have no header. Each row is a list of key | value cell pairs, in any order; its keys decide what the row is. Keys ignore case and a leading $.")}</span>
              <code className="jp" style={{ whiteSpace: "pre-wrap" }}>
                {[
                  "kanji | 一 | imi | jedna, první | onyomi | イチ | kunyomi | ひと.つ",
                  "kanji | 一 | tango | 一<いち>年<ねん>生<せい> | imi | prvák | raberu | meishi",
                  "kanji | 動 | tango | 動<うご>かす | imi | hýbat | tsukaikata | 机<つくえ>を動<うご>かす。Hýbat stolem.",
                  "ID | 1 | setto | První kandži | kijutsu | popis sady",
                  "ID | 1 | subid | 3 | setto | Lekce 3 | junban | 3 | IDS | 一, 二, 三",
                ].join("\n")}
              </code>
              <table className="table">
                <tbody>
                  {(
                    [
                      ["kanji", t("Kanji row: one character. In a word row, the kanji the word belongs to.")],
                      ["imi", t("Meaning.")],
                      ["onyomi, kunyomi", t("Readings, separated by , or 、. A dot marks okurigana (ひと.つ becomes ひと・つ). May repeat.")],
                      ["tango", t("Word row. Furigana in brackets after each kanji: 漢<かん>字<じ>, or for a whole group: <大人><おとな>.")],
                      ["anchor", t("Kanji a word written without kanji is taught with (see below).")],
                      ["raberu", t("Word label, may repeat: {labels}. Other values become notes.", { labels: "ichidan, godan, tadoushi, jidoushi, suru, i, na, fukisokuna, meishi" })],
                      ["tsukaikata", t("Example sentence, may repeat. The translation follows the last 。")],
                      ["ID, setto, kijutsu", t("Set row: set ID, name and description.")],
                      ["ID, subid, setto, junban, IDS", t("Lesson row: set ID, lesson key, name, order (number) and its kanji separated by commas.")],
                      [t("any other key"), t("Note labelled with the key. A last cell without a value is a note without a label; <br> breaks a line.")],
                    ] as const
                  ).map(([k, d]) => (
                    <tr key={k}>
                      <td>
                        <code>{k}</code>
                      </td>
                      <td>{d}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <span>{t("Trailing dashes on a key lower importance: tango- and tango-- are less important words, onyomi- / kunyomi- minor readings, a note key with - a minor note. kanji-, setto- and subid- hide the entry from published material.")}</span>
              <span>{t("Prefix a key with [md] to write its value in Markdown, e.g. [md]備考.")}</span>
              <span className="faint">{t("Keys other than readings, raberu, tsukaikata and notes may appear only once per row. A known key with no value is skipped; a value that is itself a known key counts as a missing value. Rows with a radical key are ignored, radicals come from KANJIDIC2. Delimiter (comma, semicolon or tab) and encoding are detected automatically.")}</span>
            </div>
          </details>
          <details className="panel">
            <summary>{t("Words without kanji")}</summary>
            <div className="stack" style={{ marginTop: 8 }}>
              <span>{t("Leave out the kanji key for a word written without kanji:")}</span>
              <code className="jp">tango | あっさり | imi | lehce</code>
              <span>{t("Add an anchor to teach it with a kanji. It is then listed under that kanji and follows it into every section:")}</span>
              <code className="jp">anchor | 味 | tango | あっさり | imi | lehce</code>
              <span className="faint">{t("Use anchor, not kanji, for these words. A kana spelling under a kanji key imports but is reported as an error, because it is usually a typo; fix it in the sheet as well, or the next import brings it back. A row with both keys is skipped, and so is a word containing kanji with no kanji key.")}</span>
              <span className="faint">{t("Changing the anchor in the sheet updates the word and keeps its history. Mirror mode removes kana words that are not in the sheet, including those added on the Kana words page.")}</span>
            </div>
          </details>
          <ErrorBox error={preview.error} />

          {p && (
            <>
              <section className="panel">
                <h3 style={{ marginTop: 0 }}>{t("What would change")}</h3>
                <table className="table">
                  <thead>
                    <tr>
                      <th />
                      <th>{t("Added")}</th>
                      <th>{t("Edited")}</th>
                      <th>{t("Removed")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(p.stats.changes).map(([type, c]) => (
                      <tr key={type}>
                        <td>{t(type)}</td>
                        <td>{c.create}</td>
                        <td>{c.update}</td>
                        <td>{c.delete}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="faint">{t("{n} entries already match the sheet.", { n: p.stats.unchanged.total })}</p>
              </section>

              {p.issues.length > 0 && (
                <section className="panel">
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <h3 style={{ margin: 0 }}>{t("Rows the importer had trouble with")}</h3>
                    <button className="btn small" onClick={() => setShowIssues(!showIssues)}>
                      {showIssues ? t("Hide") : t("Show {n}", { n: p.issues.length })}
                    </button>
                  </div>
                  {issues.length > 0 && !showIssues && <p className="faint">{t("{n} rows were skipped or adjusted.", { n: issues.length })}</p>}
                  {showIssues && (
                    <table className="table">
                      <tbody>
                        {p.issues.map((i, k) => (
                          <tr key={k}>
                            <td>
                              <span className={`dot ${i.severity}`} />
                            </td>
                            <td className="faint">
                              {i.sheet} {i.row > 0 && `#${i.row}`}
                            </td>
                            <td>
                              {i.message}
                              {i.cells.length > 0 && <div className="faint jp">{i.cells.join(" | ")}</div>}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </section>
              )}

              <h3>
                {t("Changes")} {p.change_total > p.changes.length && <span className="faint">({t("first {a} of {b}", { a: p.changes.length, b: p.change_total })})</span>}
              </h3>
              {p.changes.map((c, i) => (
                <div key={i} className={`change ${c.op}`}>
                  <div className="change-head">
                    <span className={`pill ${c.op === "create" ? "add" : c.op === "delete" ? "del" : "indigo"}`}>{t({ create: "Added", update: "Edited", delete: "Removed" }[c.op])}</span>
                    <span className="faint">{t(c.entity_type)}</span>
                    <span className="key">{c.key}</span>
                  </div>
                  {c.op === "update" ? <FieldDiffTable diff={docDiff(c.before, c.after)} /> : <DocumentView data={(c.after ?? c.before) as Record<string, unknown>} />}
                </div>
              ))}
            </>
          )}
        </div>

        <aside className="stack sticky">
          {p?.checks && (
            <section className="panel flush">
              <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--rule)" }} className="row">
                <b style={{ flex: 1 }}>{t("Checks on the imported data")}</b>
                <SeverityPills counts={p.checks.summary.introduced} />
              </div>
              <div style={{ maxHeight: 420, overflowY: "auto" }}>
                <FindingList findings={p.checks.introduced.slice(0, 200)} empty={t("No new issues.")} />
              </div>
            </section>
          )}
          {p && p.change_total > 0 && (
            <section className="panel stack">
              <label className="field">
                <span>{t("Proposal title")}</span>
                <input className="input" maxLength={256} value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t("Import {files}", { files: files.map((f) => f.name).join(", ") })} />
              </label>
              <ErrorBox error={create.error} />
              <button className="btn primary" disabled={create.isPending} onClick={() => create.mutate()}>
                {t("Open proposal with {n} changes", { n: p.change_total })}
              </button>
            </section>
          )}
          {p && p.change_total === 0 && <div className="ok-box">{t("The sheets match the current data.")}</div>}
        </aside>
      </div>
    </>
  );
}
