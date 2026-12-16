import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { get, post, query } from "../api/client";
import type { Catalog, CollectionData, Entity, Format, GenerateOptions, Job, Page } from "../api/types";
import { useI18n } from "../i18n";
import { Cell, ErrorBox, Segmented } from "../components/ui";
import { languageName, useContentLanguages } from "../lib/languages";

const DEFAULTS: Omit<GenerateOptions, "format" | "selection"> = {
  language: "cs",
  furigana: "hide",
  max_significance: 2,
  kana: "anchored",
  include_kanji: true,
  include_vocab: true,
  include_examples: true,
  include_notes: true,
  include_assets: false,
  reverse_cards: true,
  stroke_order: true,
  columns: 1,
};

interface PreviewResult {
  title: string;
  kanji: string[];
  kanji_count: number;
  word_count: number;
  card_count: number;
  missing: string[];
  /** Most kanji this visitor may build into one pack; null when unlimited. */
  max_kanji: number | null;
  by_significance: Record<string, number>;
}

/** Poll a job until it finishes. */
export function useJob(id: string | null) {
  return useQuery({
    queryKey: ["job", id],
    queryFn: () => get<Job>(`/jobs/${id}`),
    enabled: !!id,
    refetchInterval: (q) => (q.state.data && (q.state.data.status === "done" || q.state.data.status === "failed") ? false : 1200),
  });
}

export function JobStatus({ id }: { id: string | null }) {
  const { t } = useI18n();
  const job = useJob(id);
  if (!id || !job.data) return null;
  const j = job.data;
  if (j.status === "failed") return <div className="error-box">{j.error}</div>;
  if (j.status !== "done") return <div className="pill info">{t("Building…")}</div>;
  return (
    <div className="ok-box row" style={{ justifyContent: "space-between" }}>
      <span>
        {j.name}
        {j.info.notes ? ` · ${t("{n} cards", { n: j.info.notes })}` : ""}
      </span>
      <a className="btn add" href={j.download!} download>
        {t("Download")}
      </a>
    </div>
  );
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

export function BuildPage() {
  const { t, lang } = useI18n();
  const [params] = useSearchParams();
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<Catalog>("/catalog") });
  const collections = useQuery({
    queryKey: ["entities", "collection"],
    queryFn: () => get<Page<Entity<CollectionData>>>(`/entities${query({ type: "collection", limit: 1000 })}`),
  });
  const [format, setFormat] = useState<Format>((params.get("format") as Format) ?? "anki");
  const [source, setSource] = useState<"course" | "list">(params.get("kanji") ? "list" : "course");
  const [collectionId, setCollectionId] = useState(params.get("ordering") ?? "");
  const [lessons, setLessons] = useState<string[]>(params.getAll("section"));
  const [kanjiText, setKanjiText] = useState(params.get("kanji") ?? "");
  const { languages, primary } = useContentLanguages();
  const [opts, setOpts] = useState<typeof DEFAULTS>({ ...DEFAULTS, language: params.get("language") ?? lang });
  useEffect(() => {
    if (languages.length && !languages.includes(opts.language)) setOpts((o) => ({ ...o, language: primary ?? languages[0] }));
  }, [languages, primary, opts.language]);
  const [jobId, setJobId] = useState<string | null>(null);

  useEffect(() => {
    if (!collectionId && collections.data?.items.length) setCollectionId(collections.data.items[0].id);
  }, [collections.data, collectionId]);
  const course = collections.data?.items.find((c) => c.id === collectionId);

  const options: GenerateOptions = useMemo(
    () => ({
      ...opts,
      format,
      selection:
        source === "course"
          ? { collection_id: collectionId || null, lesson_keys: lessons.length ? lessons : null }
          : { kanji: Array.from(kanjiText).filter((c) => /[一-龯㐀-䶿々]/u.test(c)) },
    }),
    [opts, format, source, collectionId, lessons, kanjiText],
  );
  const ready = source === "course" ? !!collectionId : (options.selection.kanji?.length ?? 0) > 0;
  const debounced = useDebounced(options, 400);
  const preview = useQuery({
    queryKey: ["generate-preview", debounced],
    queryFn: () => post<PreviewResult>("/generate/preview", { options: debounced }),
    enabled: ready,
    placeholderData: (prev) => prev,
  });
  useEffect(() => setJobId(null), [options]);

  const generate = useMutation({
    mutationFn: () => post<Job>("/generate", { options }),
    onSuccess: (job) => setJobId(job.id),
  });

  const set = <K extends keyof typeof opts>(key: K, value: (typeof opts)[K]) => setOpts({ ...opts, [key]: value });
  const toggle = (key: keyof typeof opts, label: string, hint?: string) => (
    <label className="check">
      <input type="checkbox" checked={opts[key] as boolean} onChange={(e) => set(key, e.target.checked as never)} />
      <span>
        {label}
        {hint && <div className="faint">{hint}</div>}
      </span>
    </label>
  );
  const isPaper = format === "pdf" || format === "html";
  const tooBig = preview.data?.max_kanji != null && preview.data.kanji_count > preview.data.max_kanji;

  return (
    <>
      <h1>{t("Build a pack")}</h1>
      <p className="lede">{t("Choose the kanji and how you want to study them. The pack is made from the current data.")}</p>

      <div className="grid2">
        <div className="stack">
          <section className="panel stack">
            <b>{t("Format")}</b>
            <div className="cards" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))", gap: 8 }}>
              {(catalog.data?.formats ?? []).map((f) => (
                <button
                  key={f.format}
                  className="panel"
                  style={{ textAlign: "left", cursor: "pointer", borderColor: format === f.format ? "var(--indigo)" : undefined, background: format === f.format ? "var(--indigo-soft)" : undefined }}
                  onClick={() => setFormat(f.format)}
                  aria-pressed={format === f.format}
                >
                  <b>{t(f.title)}</b>
                  <div className="faint">{t(f.description)}</div>
                </button>
              ))}
            </div>
          </section>

          <section className="panel stack">
            <b>{t("Which kanji")}</b>
            <Segmented
              label={t("Which kanji")}
              value={source}
              onChange={setSource}
              options={[
                ["course", t("From an ordering")],
                ["list", t("My own list")],
              ]}
            />
            {source === "course" ? (
              <>
                <select className="select" value={collectionId} onChange={(e) => (setCollectionId(e.target.value), setLessons([]))}>
                  {collections.data?.items.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.data.name}
                    </option>
                  ))}
                </select>
                {course && (
                  <div className="stack" style={{ gap: 4 }}>
                    <span className="faint">{t("Sections (none ticked = whole ordering)")}</span>
                    {[...course.data.lessons]
                      .sort((a, b) => a.order - b.order)
                      .map((l) => (
                        <label key={l.key} className="check">
                          <input
                            type="checkbox"
                            checked={lessons.includes(l.key)}
                            onChange={(e) => setLessons(e.target.checked ? [...lessons, l.key] : lessons.filter((k) => k !== l.key))}
                          />
                          <span>
                            {l.name} <span className="faint jp">{l.kanji.join("")}</span>
                          </span>
                        </label>
                      ))}
                  </div>
                )}
              </>
            ) : (
              <label className="field">
                <span>{t("Type or paste kanji in the order you want them")}</span>
                <textarea className="textarea jp" style={{ fontSize: 22 }} value={kanjiText} onChange={(e) => setKanjiText(e.target.value)} placeholder="日月火水木金土" />
              </label>
            )}
          </section>

          <section className="panel stack">
            <b>{t("Content")}</b>
            <label className="field">
              <span>{t("Language")}</span>
              <select className="select" value={opts.language} onChange={(e) => set("language", e.target.value)}>
                {languages.map((code) => (
                  <option key={code} value={code}>
                    {languageName(code, lang)}
                  </option>
                ))}
              </select>
              <span className="faint">{t("Only what has a meaning in this language goes into the pack.")}</span>
            </label>
            <div className="row">
              <span className="muted">{t("Furigana")}</span>
              <Segmented
                label={t("Furigana")}
                value={opts.furigana}
                onChange={(v) => set("furigana", v)}
                options={[
                  ["show", t("Shown")],
                  ["hide", isPaper && format === "pdf" ? t("Left out") : t("Tap to show")],
                  ["none", t("None")],
                ]}
              />
            </div>
            <div className="row">
              <span className="muted">{t("Words")}</span>
              <Segmented
                label={t("Words")}
                value={opts.max_significance}
                onChange={(v) => set("max_significance", v)}
                options={[
                  [0, t("Only learnable now")],
                  [1, t("+ later in the section")],
                  [2, t("All")],
                ]}
              />
            </div>
            <span className="faint">{t("A word is “learnable now” when you already know all of its kanji at that point of the ordering.")}</span>
            <div className="row">
              <span className="muted">{t("Kana words")}</span>
              <Segmented
                label={t("Kana words")}
                value={opts.kana}
                onChange={(v) => set("kana", v)}
                options={[
                  ["anchored", t("With their kanji")],
                  ["first", t("All at the start")],
                  ["last", t("All at the end")],
                ]}
              />
            </div>
            <span className="faint">
              {opts.kana === "anchored"
                ? t("Words written without kanji appear under their anchor kanji. Words with no anchor are left out.")
                : t("Every word written without kanji goes into one block, whatever its anchor and even if its kanji is not in this pack.")}
            </span>
            {toggle("include_kanji", t("Kanji cards"))}
            {toggle("include_vocab", t("Words"))}
            {toggle("include_examples", t("Example sentences"))}
            {toggle("include_notes", t("Notes"))}
            {toggle("include_assets", t("Attached images and audio"), t("Only files with a cleared licence."))}
            {format === "anki" && (
              <>
                {toggle("reverse_cards", t("Also meaning → Japanese cards"))}
                {toggle("stroke_order", t("Stroke-order practice on kanji cards"))}
              </>
            )}
            {isPaper && (
              <div className="row">
                <span className="muted">{t("Layout")}</span>
                <Segmented
                  label={t("Layout")}
                  value={opts.columns}
                  onChange={(v) => set("columns", v)}
                  options={[
                    [1, t("One column")],
                    [2, t("Two columns")],
                  ]}
                />
              </div>
            )}
            <label className="field">
              <span>{t("Title (optional)")}</span>
              <input className="input" value={opts.title ?? ""} onChange={(e) => set("title", e.target.value || null)} placeholder={preview.data?.title} />
            </label>
          </section>
        </div>

        <aside className="stack sticky">
          <section className="panel stack">
            <b>{preview.data?.title ?? t("Your pack")}</b>
            {preview.data ? (
              <>
                <div className="lesson-strip">
                  {preview.data.kanji.slice(0, 40).map((c) => (
                    <Cell key={c} char={c} size="xs" />
                  ))}
                  {preview.data.kanji.length > 40 && <span className="faint" style={{ marginLeft: 8 }}>+{preview.data.kanji.length - 40}</span>}
                </div>
                <dl className="kv">
                  <dt>{t("Kanji")}</dt>
                  <dd>{preview.data.kanji_count}</dd>
                  <dt>{t("Words")}</dt>
                  <dd>
                    {preview.data.word_count}{" "}
                    <span className="faint">
                      ({t("now")} {preview.data.by_significance["0"]}, {t("later")} {preview.data.by_significance["1"] + preview.data.by_significance["2"]})
                    </span>
                  </dd>
                  {format === "anki" && (
                    <>
                      <dt>{t("Cards")}</dt>
                      <dd>{preview.data.card_count}</dd>
                    </>
                  )}
                </dl>
                {preview.data.missing.length > 0 && <span className="pill warning jp">{t("Not in the database")}: {preview.data.missing.join("")}</span>}
                {tooBig && (
                  <span className="pill warning">
                    {t("Without an account a pack can hold at most {n} kanji. Pick fewer, or sign in.", { n: preview.data.max_kanji ?? 0 })}
                  </span>
                )}
              </>
            ) : (
              <span className="faint">{t("Choose some kanji.")}</span>
            )}
            <ErrorBox error={preview.error ?? generate.error} />
            <button className="btn primary" disabled={!ready || !preview.data?.kanji_count || tooBig || generate.isPending} onClick={() => generate.mutate()}>
              {t("Build")}
            </button>
            <JobStatus id={jobId} />
            {format === "anki" && <span className="faint">{t("Importing an updated deck into Anki keeps your review history.")}</span>}
          </section>
        </aside>
      </div>
    </>
  );
}
