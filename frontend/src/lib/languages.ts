import type { TranslationKey } from '../i18n/en';
import type { DeckMeta } from '../types';

const NAME_KEYS: Record<string, TranslationKey> = {
  cs: 'language.cs',
  en: 'language.en',
  hr: 'language.hr',
};

/** A meaning language's name in the app's language; a code without one shows as it is. */
export function languageName(code: string, t: (key: TranslationKey) => string): string {
  const key = NAME_KEYS[code];
  return key ? t(key) : code;
}

/** Every language the courses in the list have meanings in, in KanjiBase's order. */
export function courseLanguages(decks: Pick<DeckMeta, 'coverage'>[]): string[] {
  return [...new Set(decks.flatMap((deck) => (deck.coverage ?? []).map((item) => item.language)))];
}

/**
 * How complete a course is in a language, in whole percent; `null` for a deck
 * that is not a course. Rounded down: 100 means nothing is missing.
 */
export function coverageIn(deck: Pick<DeckMeta, 'coverage'>, language: string): number | null {
  if (!deck.coverage?.length) return null;
  return Math.floor(deck.coverage.find((item) => item.language === language)?.percent ?? 0);
}

/**
 * What to say about a course missing meanings in a language, whose words are
 * then not asked there; `null` for a complete course or a personal deck.
 */
export function coverageNote(
  deck: Pick<DeckMeta, 'coverage'>,
  language: string,
  t: (key: TranslationKey, values?: Record<string, string | number>) => string,
): string | null {
  const percent = coverageIn(deck, language);
  if (percent === null || percent >= 100) return null;
  return t('myDecks.coverage', { language: languageName(language, t), percent });
}

/**
 * A deck's name in the meaning language. Names are labels, not something to
 * learn, so unlike a meaning a missing one falls back to the primary name.
 */
export function titleOf(deck: { title: string; titles?: Record<string, string> }, language: string): string {
  return deck.titles?.[language] || deck.title;
}

/** A lesson's name, by the same rule as `titleOf`. */
export function lessonNameOf(lesson: { name: string; names?: Record<string, string> }, language: string): string {
  return lesson.names?.[language] || lesson.name;
}
