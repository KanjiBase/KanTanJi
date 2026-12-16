// Shapes returned by the KanjiBase API (see backend/kanjibase/api).

export type ContentType = "kanji" | "vocab" | "collection" | "asset";
/** A translation is one entry's text in one language, proposed and reviewed like an entry. */
export type EntityType = ContentType | "translation";
export type Severity = "error" | "warning" | "info";
export type Role = "contributor" | "reviewer" | "admin";

export interface Note {
  label: string;
  text: string;
  format: "plain" | "markdown";
  /** 0 = normal; higher = less important (the sheets' "備考-"). */
  significance?: number;
}

export interface Reading {
  text: string;
  /** 0 = main reading; higher = less important (the sheets' "onyomi-"). */
  significance: number;
}

export interface KanjiData {
  char: string;
  meaning: Record<string, string>;
  /** Entries saved before readings had an importance hold plain strings; read them with readingList(). */
  onyomi: Reading[];
  kunyomi: Reading[];
  radical: number | null;
  significance: number;
  notes: Note[];
  /** Source tags (jlpt:N5, wk:12) and free tags. */
  tags: string[];
}

export interface Example {
  text: string;
  translation: string;
}

export interface VocabData {
  /** Null for a word written without kanji. */
  kanji: string | null;
  /** Kanji such a word travels with, if any. */
  anchor?: string | null;
  tango: string;
  meaning: Record<string, string>;
  labels: string[];
  examples: Example[];
  significance: number;
  position: number;
  notes: Note[];
  anki_guid: string | null;
  /** Source tags (genki:L03, jlpt:N5, wk:12) and free tags. Missing on entries saved before tags existed. */
  tags?: string[];
}

export interface Lesson {
  key: string;
  name: string;
  order: number;
  kanji: string[];
  hidden: boolean;
  slug?: string | null;
}

export interface CollectionData {
  name: string;
  description: string;
  legacy_id: string | null;
  lessons: Lesson[];
  published: boolean;
  slug?: string | null;
}

export interface AssetLink {
  entity_type: "kanji" | "vocab";
  entity_id: string;
  role: string;
}

export interface AssetData {
  title: string;
  description: string;
  license: string;
  attribution: string;
  source_url: string;
  file: string;
  mime: string;
  size: number;
  links: AssetLink[];
}

export interface Entity<D = Record<string, unknown>> {
  id: string;
  type: EntityType;
  key: string;
  data: D;
  revision_id: number;
  created_revision_id: number;
}

export interface Radical {
  number: number;
  radical: string;
  variants: string[];
  strokes: number;
  meaning: Record<string, string>;
}

export interface KanjidicEntry {
  on: string[];
  kun: string[];
  rad: number | null;
  strokes: number | null;
  grade: number | null;
  jlpt: number | null;
  freq: number | null;
  en: string[];
}

export interface KanjiDetail {
  kanji: Entity<KanjiData>;
  vocab: Entity<VocabData>[];
  reference: { kanjidic: KanjidicEntry | null; radical: Radical | null; radical_source: string | null };
  open_proposals: number[];
}

export interface Fix {
  label: string;
  entity_type: EntityType;
  entity_id: string;
  /** The document after the fix; null deletes the entry. */
  data: Record<string, unknown> | null;
  /** False for a judgement call, which is never applied in bulk. */
  safe: boolean;
}

export interface Finding {
  id: string;
  rule: string;
  severity: Severity;
  entity_type: EntityType;
  entity_id: string;
  key: string;
  field: string | null;
  message: string;
  fix: Fix | null;
  related: string[];
  /** Kanji page the finding belongs to (health dashboard only). */
  kanji?: string | null;
  /** Open proposal already changing this entry (health dashboard only). */
  proposal?: number | null;
}

export type SeverityCount = Record<Severity, number>;

export interface Delta {
  summary: { introduced: SeverityCount; resolved: SeverityCount; remaining: SeverityCount };
  introduced: Finding[];
  resolved: Finding[];
  remaining: Finding[];
}

export interface Rule {
  code: string;
  title: string;
  description: string;
  severity: Severity;
  category: string;
  needs_reference: boolean;
}

export interface Health {
  summary: SeverityCount;
  by_rule: Record<string, number>;
  suppressed: number;
  skipped_rules: string[];
  findings: Finding[];
}

export interface FieldChange {
  field: string;
  before: unknown;
  after: unknown;
  added?: unknown[];
  removed?: unknown[];
}

export type ChangeOp = "create" | "update" | "delete";
export type ChangeState = "clean" | "rebased" | "conflict" | "gone" | "exists";

export interface ProposalChange {
  id: number;
  op: ChangeOp;
  entity_type: EntityType;
  entity_id: string;
  key: string;
  status: "pending" | "accepted" | "rejected";
  state: ChangeState | null;
  conflicts: string[];
  base: Record<string, unknown> | null;
  data: Record<string, unknown> | null;
  head: Record<string, unknown> | null;
  result: Record<string, unknown> | null;
  diff: FieldChange[];
  diff_from_head: FieldChange[] | null;
  /** Translations: the entry and language the text belongs to. */
  target?: { id: string; type: ContentType; lang: string } | null;
}

export type ProposalStatus = "open" | "changes_requested" | "merged" | "rejected" | "withdrawn";

export interface ProposalAuthor {
  name: string;
  user_id: string | null;
  username: string | null;
  role: Role | null;
  client: string | null;
  anonymous: boolean;
  email: string | null;
}

export interface ProposalSummary {
  id: number;
  title: string;
  description: string;
  status: ProposalStatus;
  source: "web" | "csv" | "sheets" | "autofix" | "api";
  author: ProposalAuthor;
  trusted: boolean;
  base_revision_id: number | null;
  merged_revision_id: number | null;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  counts: Record<ChangeOp, number>;
  change_status: Record<"pending" | "accepted" | "rejected", number>;
  keys: string[];
  check_summary: Partial<SeverityCount>;
  comment_count: number;
}

export interface Comment {
  id: number;
  author: string;
  author_id: string | null;
  change_id: number | null;
  body: string;
  created_at: string;
}

export interface ProposalDetail extends ProposalSummary {
  changes: ProposalChange[];
  change_total: number;
  states: Record<string, number>;
  checks: Delta | null;
  comments: Comment[];
  overlapping_proposals: number[];
  permissions: { edit: boolean; review: boolean; withdraw: boolean };
}

export interface AuthorGroup {
  author_id: string | null;
  client: string | null;
  name: string;
  open: number;
  last: string;
}

export interface User {
  id: string;
  username: string;
  display_name: string;
  email: string | null;
  role: Role;
  active: boolean;
  /** Languages whose texts this person may review without the reviewer role. */
  review_languages: string[];
}

export interface Page<T> {
  total: number;
  items: T[];
}

export interface Revision {
  id: number;
  message: string;
  proposal_id: number | null;
  proposer: string;
  merged_by: string | null;
  change_count: number;
  created_at: string;
}

export interface HistoryEntry {
  revision_id: number;
  message: string;
  proposal_id: number | null;
  proposer: string;
  merged_by: string | null;
  created_at: string;
  op: ChangeOp;
  data: Record<string, unknown> | null;
  diff: FieldChange[];
}

export interface Meta {
  labels: string[];
  licenses: string[];
  /** Content languages, the primary one first. */
  languages: string[];
  /** Language every entry must have a meaning in. */
  primary_language: string;
  attribution: string;
  reference: { kanjidic: boolean; words: boolean };
}

export interface WordReading {
  reading: string;
  furigana: string;
  irregular: boolean;
}

export type Format = "anki" | "pdf" | "html" | "json" | "lively";
export type KanaPlacement = "anchored" | "first" | "last";

export interface GenerateOptions {
  format: Format;
  selection: { collection_id?: string | null; lesson_keys?: string[] | null; kanji?: string[] | null };
  language: string;
  furigana: "show" | "hide" | "none";
  max_significance: number;
  kana: KanaPlacement;
  include_kanji: boolean;
  include_vocab: boolean;
  include_examples: boolean;
  include_notes: boolean;
  include_assets: boolean;
  reverse_cards: boolean;
  stroke_order: boolean;
  columns: 1 | 2;
  title?: string | null;
}

export interface Job {
  id: string;
  format: Format;
  status: "queued" | "running" | "done" | "failed";
  revision_id: number;
  error: string | null;
  name: string | null;
  info: { kanji?: number; words?: number; notes?: number; missing?: string[] };
  download: string | null;
}

/** Link name of a ready-made file -> its public path and size. */
export type DownloadLinks = Record<string, { url: string; size: number }>;

export interface PublishingItem {
  ordering: string;
  section: string | null;
  language?: string;
  format: string;
  state: "waiting" | "building" | "built" | "reused" | "kept" | "failed" | "skipped";
  seconds: number | null;
}

export interface PublishingProgress {
  total: number;
  done: number;
  reused: number;
  kept?: number;
  failed: number;
  current: string | null;
  items: PublishingItem[];
}

export interface PublishingStatus {
  enabled: boolean;
  release: string | null;
  revision_id: number | null;
  current: {
    revision_id: number;
    finished_at: string | null;
    size: number;
    error_count: number;
    stale_count?: number;
    progress: PublishingProgress;
    /** Every published ordering in every language, and why it has no downloads there, if it has none. */
    coverage?: LanguageCoverage[];
    errors?: string[];
  } | null;
  build: { status: string; force: boolean; revision_id: number; started_at: string; progress: PublishingProgress } | null;
  /** Percent of an ordering's kanji and words a language needs before the ordering is published in it. */
  threshold: number;
}

export interface LanguageCoverage {
  id: string;
  /** In the primary language. */
  name: string;
  language: string;
  percent: number;
  published: boolean;
  reason: "coverage" | "name" | "empty" | null;
  unnamed_sections: string[];
}

export interface CatalogCollection {
  id: string;
  /** In the catalogue's language; null while it has no name there. */
  name: string | null;
  primary_name: string;
  description: string;
  lessons: { key: string; name: string | null; kanji: string[]; order: number; downloads: DownloadLinks }[];
  kanji_count: number;
  /** Percent of its kanji and words with a meaning in the catalogue's language. */
  coverage: number;
  published: boolean;
  /** Languages it has downloads in. */
  languages: string[];
  downloads: DownloadLinks;
}

export interface Catalog {
  release: string | null;
  revision_id: number | null;
  language: string;
  languages: string[];
  threshold: number;
  collections: CatalogCollection[];
  formats: { format: Format; title: string; description: string }[];
  download_formats: { key: string; title: string; description: string }[];
  attribution: string;
  publishing: boolean;
}

export interface ImportPreview {
  stats: { changes: Record<string, Record<ChangeOp, number>>; unchanged: { total: number } };
  issues: { sheet: string; row: number; severity: Severity; message: string; cells: string[] }[];
  changes: { op: ChangeOp; entity_type: EntityType; key: string; before: Record<string, unknown> | null; after: Record<string, unknown> | null }[];
  change_total: number;
  checks: Delta | null;
}

export interface ChangeInput {
  op: ChangeOp;
  entity_type: EntityType;
  entity_id?: string | null;
  data?: Record<string, unknown> | null;
}

// -- translations -------------------------------------------------------------

export interface NoteText {
  label: string;
  text: string;
}

export interface ExampleText {
  /** The Japanese sentence it translates. */
  text: string;
  translation: string;
}

export interface LessonText {
  key: string;
  name: string;
}

/** One entry's text in one language. */
export interface TranslationDoc {
  target_type: ContentType;
  target_id: string;
  lang: string;
  meaning: string;
  notes: NoteText[];
  examples: ExampleText[];
  description: string;
  name: string;
  lessons: LessonText[];
  title: string;
  attribution: string;
  /** Set by the server: what the entry looked like when this text was written. */
  source?: string;
}

export interface LanguageText {
  /** Id of the translation entity (whether it exists yet or not). */
  id: string;
  data: TranslationDoc | null;
  /** The essential text is there: the entry exists in this language. */
  exists: boolean;
  /** Parts other languages have and this one lacks: meaning, notes.0, examples.2, lessons.<key>, name, … */
  missing: string[];
  /** The entry changed since this text was written. */
  outdated: boolean;
  /** Texts of parts the entry no longer has: examples:<sentence>, lessons:<key>, notes.3. */
  orphans: string[];
  complete: boolean;
}

export interface EntryText {
  id: string;
  type: ContentType;
  key: string;
  revision_id: number;
  /** The entry without its texts (readings, sentences, lesson structure). */
  entry: Record<string, unknown>;
  translations: Record<string, LanguageText>;
}

export interface CoverageCounts {
  exists: number;
  complete: number;
  missing: number;
  outdated: number;
  orphans: number;
}

export interface Coverage {
  languages: string[];
  primary_language: string;
  collection_id: string | null;
  /** Kanji and words in scope. */
  total: number;
  overall: Record<string, CoverageCounts & { percent: number }>;
  types: Record<string, { total: number; languages: Record<string, CoverageCounts> }>;
}

export type GapStatus = "incomplete" | "missing" | "outdated" | "orphans" | "all";
