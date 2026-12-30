/**
 * Checks word tags on the device against the server's rules.
 *
 * Choosing tags in practice narrows the words group by group — any tag within
 * a group, all groups at once. The device picks the words of an offline
 * session (`deckVocab`), and the server re-grades it with `Deck.vocab_in`, so
 * both are held to `data/tag-filter-fixtures.json` (`backend/smoke_test.py`
 * checks the server side). Also: tags named by rule, in display order, and
 * counted over the chosen lessons only.
 *
 *   npm run check:tags        # no server needed
 */

import { readFileSync } from 'node:fs';

import { allowedLanguages, defaultLanguages, homeworkLanguage, homeworkWords } from '../src/lib/homeworkLanguage.ts';
import { aboutWord } from '../src/lib/wordAbout.ts';
import { buildOfflineSession, gradeOffline } from '../src/offline/session.ts';
import { countTags, matchesTags, shortTagName, sortTags, tagGroup, tagName } from '../src/lib/tags.ts';
import { deckVocab } from '../src/offline/generators.ts';
import type { DeckDetail, VocabItem } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type Fixtures = {
  groups: { tag: string; group: string }[];
  cases: { word: string[]; chosen: string[]; in: boolean; why: string }[];
};
const fixtures = JSON.parse(
  readFileSync(new URL('../../data/tag-filter-fixtures.json', import.meta.url), 'utf8'),
) as Fixtures;

const word = (id: string, labels: string[], lesson: string | null = null): VocabItem => ({
  id,
  deck_id: 'd',
  kanji: '',
  tango_raw: id,
  surface: id,
  reading: id,
  segments: [],
  imi: id,
  labels,
  lesson,
});
const deckOf = (items: VocabItem[], lessons: string[] = []): DeckDetail =>
  ({
    id: 'd',
    title: 'd',
    entries: [{ kanji: '', kana: true, onyomi: [], kunyomi: [], vocab: items }],
    lessons: lessons.map((key) => ({ key, name: key, kanji: [] })),
  }) as unknown as DeckDetail;

console.log('groups and the filter (shared fixtures)');
let agree = 0;
for (const { tag, group } of fixtures.groups) {
  const got = tagGroup(tag);
  if (got === group) agree += 1;
  else check(false, `${tag} is in ${group}, not ${got}`);
}
fixtures.cases.forEach((item, index) => {
  const deck = deckOf([word(`w${index}`, item.word)]);
  const viaDeck = deckVocab(deck, { labels: item.chosen }).length === 1;
  const direct = matchesTags(item.word, item.chosen);
  if (viaDeck === item.in && direct === item.in) agree += 1;
  else check(false, `${JSON.stringify(item)}: deckVocab ${viaDeck}, matchesTags ${direct}`);
});
check(
  agree === fixtures.groups.length + fixtures.cases.length,
  `${fixtures.groups.length} groups and ${fixtures.cases.length} choices agree with the server`,
);

console.log('names and order');
// A stand-in translator: the key and its values, so the rule shows through.
const t = ((key: string, values?: Record<string, unknown>) =>
  values ? `${key}(${Object.values(values).join(',')})` : key) as Parameters<typeof tagName>[1];
check(tagName('godan', t) === 'tags.godan', 'a grammar label by its name');
check(tagName('genki:L03', t) === 'tags.genkiLesson(3)', 'genki:L03 is Genki lesson 3');
check(tagName('jlpt:N5', t) === 'JLPT N5', 'jlpt:N5 is JLPT N5');
check(tagName('wk:12', t) === 'tags.wkLevel(12)', 'wk:12 is WaniKani level 12');
check(tagName('numbers', t) === 'numbers' && tagName('toString', t) === 'toString', 'anything else as written');
check(shortTagName('jlpt:N4', t) === 'N4' && shortTagName('wk:7', t) === 'WK 7', 'short names for a kanji tile');
const order = sortTags(
  ['zebra', 'wk:10', 'genki:L10', 'jlpt:N1', 'meishi', 'wk:2', 'godan', 'genki:L02', 'jlpt:N5', 'apple'].map((tag) => ({ tag })),
).map(({ tag }) => tag);
check(
  order.join(' ') === 'godan meishi genki:L02 genki:L10 jlpt:N5 jlpt:N1 wk:2 wk:10 apple zebra',
  `word type, Genki, JLPT from N5, WaniKani, then the rest A–Z (${order.join(' ')})`,
);

console.log('counts follow the chosen lessons');
const deck = deckOf(
  [
    word('a', ['godan', 'genki:L01'], 'L1'),
    word('b', ['godan', 'genki:L02'], 'L2'),
    word('c', ['meishi', 'genki:L02'], 'L2'),
    word('d', [], 'L2'),
  ],
  ['L1', 'L2'],
);
const counts = (lessonKeys: string[]) =>
  Object.fromEntries(countTags(deckVocab(deck, { lessonKeys })).map(({ tag, count }) => [tag, count]));
const all = counts([]);
const l2 = counts(['L2']);
check(all.godan === 2 && all['genki:L01'] === 1 && all.meishi === 1, 'every lesson: godan 2, Genki L1 1, noun 1');
check(l2.godan === 1 && l2['genki:L02'] === 2 && l2['genki:L01'] === undefined, 'lesson 2 only: godan 1, Genki L2 2, no Genki L1');

console.log('homework in another language');
const courseWord = (id: string, meanings: Record<string, string>): VocabItem => ({
  ...word(id, [], 'L1'),
  imi: meanings.cs ?? '',
  meanings,
  library: true,
});
const course: DeckDetail = {
  ...deckOf(
    [
      courseWord('a', { cs: 'jedna', hr: 'jedan' }),
      courseWord('b', { cs: 'dva', hr: 'dva' }),
      courseWord('c', { cs: 'tři' }),
      courseWord('d', { hr: 'četiri' }),
    ],
    ['L1'],
  ),
  languages: ['cs', 'hr', 'en'],
};
const homework = { mode: 'tango_to_imi', meaning_languages: ['cs', 'hr'] };
const inCroatian = homeworkWords(course, homework, 'hr');
check(inCroatian.missing === 1 && inCroatian.total === 4 && inCroatian.canStart, 'Croatian misses 1 of the 4 words of the allowed languages');
const czechOnly = { mode: 'tango_to_imi', meaning_languages: ['cs'] };
check(homeworkWords(course, czechOnly, 'cs').missing === 0, 'the only allowed language misses none');
check(!homeworkWords(course, homework, 'en').canStart, 'a language without words cannot be started');
check(
  allowedLanguages(czechOnly, course).join() === 'cs' &&
    allowedLanguages({ meaning_languages: null }, course).join() === 'cs,hr,en' &&
    allowedLanguages({ meaning_languages: null }, null).length === 0,
  "a student chooses among the teacher's languages; homework from before the choice, among the deck's",
);
check(
  homeworkLanguage(['cs', 'hr'], 'hr') === 'hr' && homeworkLanguage(['cs', 'hr'], 'en') === 'cs' && homeworkLanguage([], 'en') === null,
  "starts in the student's own language if allowed, else in the first allowed",
);

const deckLanguages = ['cs', 'en', 'hr'];
check(
  defaultLanguages([{ meaning_language: 'hr' }], deckLanguages).join() === 'hr' &&
    defaultLanguages([{ meaning_language: 'hr' }, { meaning_language: null }], deckLanguages).join() === 'cs,hr' &&
    defaultLanguages([{ meaning_language: 'de' }], deckLanguages).join() === 'cs' &&
    defaultLanguages([], deckLanguages).join() === 'cs' &&
    defaultLanguages([{ meaning_language: 'hr' }], []).length === 0,
  "new homework follows its classes' languages, else the course's",
);

console.log('notes and examples');
const noted: VocabItem = {
  ...courseWord('水', { cs: 'voda', hr: 'voda' }),
  reading: 'みず',
  notes: {
    cs: [
      { label: 'dál', text: 'méně důležité', significance: 1 },
      { label: '', text: 'první', significance: 0 },
    ],
    hr: [],
  },
  examples: [
    { text: '水を飲む', segments: [{ text: '水', ruby: 'みず' }, { text: 'を飲む', ruby: null }], translations: { cs: 'pít vodu' } },
    { text: '水', segments: [{ text: '水', ruby: 'みず' }], translations: { en: 'water' } },
  ],
};
const about = aboutWord(noted, 'cs');
check(
  about?.notes.map((note) => note.text).join('|') === 'první|méně důležité',
  'notes in order of importance',
);
check(about?.examples.map((item) => item.translation).join() === 'pít vodu', 'an example without a translation is not shown');
check(aboutWord(noted, 'hr') === null, 'nothing is borrowed from another language');
const played = buildOfflineSession(deckOf([noted], ['L1']), 'tango_to_reading', 1, 4, { language: 'cs' });
check(!JSON.stringify(played).includes('pít vodu'), 'an unanswered question does not carry them');
const answer = gradeOffline(played.id, played.questions[0].id, { text: 'みず' });
check(answer.is_correct && answer.about?.examples.length === 1, 'the answer does');

if (failures) {
  console.log(`\n${failures} check(s) failed`);
  process.exit(1);
}
console.log('\nall tag checks passed');
