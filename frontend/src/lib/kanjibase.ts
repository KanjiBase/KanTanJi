import { API_ORIGIN } from '../config/env';

/**
 * Links to KanjiBase's own pages, which this app's backend serves under `/db/`.
 * Both open without signing in.
 */

/** A KanjiBase word: its kanji's page, scrolled to the word (KanjiBase's `/entity/` redirect). */
export function kanjibaseWordUrl(entityId: string): string {
  return `${API_ORIGIN}/db/entity/${encodeURIComponent(entityId)}`;
}

/** A kanji's page in KanjiBase. */
export function kanjibaseKanjiUrl(kanji: string): string {
  return `${API_ORIGIN}/db/kanji/${encodeURIComponent(kanji)}`;
}
