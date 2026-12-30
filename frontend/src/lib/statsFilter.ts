import type { KanjiStat, MistakeKind, StatsReport, WordStat } from '../types';
import type { ProgressChoice } from './preferences';

/** What a report looks back over (days, 0 for all time) and is narrowed to; `null` is everything. */
export type ReportFilter = {
  days: number;
  deckId: string | null;
  /** Of the deck chosen. */
  lesson: string | null;
  mode: string | null;
  skill: string | null;
  source: string | null;
  tags: string[];
  /** Which kind of mistake the problems listed were made with; applied on the device. */
  kind: string | null;
};

export const DEFAULT_FILTER: ReportFilter = {
  days: 30, deckId: null, lesson: null, mode: null, skill: null, source: null, tags: [], kind: null,
};

/** The filters under "More". */
export const HIDDEN = { skill: null, source: null, tags: [] as string[], kind: null } satisfies Partial<ReportFilter>;

export const hiddenCount = (filter: ReportFilter): number =>
  [filter.skill, filter.source, filter.kind, ...filter.tags].filter(Boolean).length;

/** Whether the server has to work it out anew: the device saves only periods, decks and classes. */
export const isNarrowed = ({ lesson, mode, skill, source, tags }: Omit<Partial<ReportFilter>, 'days'>): boolean =>
  Boolean(lesson || mode || skill || source || tags?.length);

export function filterOf(saved: ProgressChoice | null, periods: readonly number[]): ReportFilter {
  if (!saved) return DEFAULT_FILTER;
  return {
    days: periods.includes(saved.days) ? saved.days : DEFAULT_FILTER.days,
    deckId: saved.deck_id ?? null,
    lesson: saved.lesson ?? null,
    mode: saved.mode ?? null,
    skill: saved.skill ?? null,
    source: saved.source ?? null,
    tags: saved.tags ?? [],
    kind: saved.kind ?? null,
  };
}

export const choiceOf = ({ deckId, ...rest }: ReportFilter): ProgressChoice => ({ ...rest, deck_id: deckId });

const MOST_WORDS = 15;
/** As many as one session of "Practise these" takes. */
export const MOST_PRACTISED = 20;

/** The words going wrong, worst first: those judged and not strong, or those a kind of mistake was made on. */
export function problemWords({ words, thresholds }: Pick<StatsReport, 'words' | 'thresholds'>, kind: string | null): WordStat[] {
  if (kind) {
    const made = (word: WordStat) => word.mistakes?.[kind as MistakeKind] ?? 0;
    return words.filter((word) => made(word) > 0).sort((a, b) => made(b) - made(a)).slice(0, MOST_WORDS);
  }
  return words.filter((word) => word.answers >= thresholds.min_answers && word.accuracy < thresholds.strong).slice(0, MOST_WORDS);
}

export function problemKanji({ kanji }: Pick<StatsReport, 'kanji'>, kind: string | null): KanjiStat[] {
  return kind ? kanji.filter((one) => one.mistakes[kind] > 0) : kanji.filter((one) => one.status === 'weak');
}

/** What "Practise these" asks about, named as `refOf` does: the words listed, then the weak kanji. */
export function problemItems(report: Pick<StatsReport, 'words' | 'kanji' | 'thresholds'>, kind: string | null): string[] {
  const words = problemWords(report, kind).flatMap((word) => (word.item ? [word.item] : []));
  return [...new Set([...words, ...problemKanji(report, kind).map((one) => `kanji:${one.kanji}`)])].slice(0, MOST_PRACTISED);
}
