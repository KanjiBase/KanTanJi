/**
 * Checks how the deck builder splits a deck into lessons and what ticking
 * them picks.
 *
 * The deck is shaped like an imported textbook: its words without kanji are
 * filed lesson by lesson (Lekce 1–3), its kanji sit in Lekce 2–3, and one word
 * names a lesson the deck does not have.
 *
 *   npm run check:builder        # no server needed
 */

import { groupEntries, lessonGroups, NO_LESSON } from '../src/lib/builderLessons.ts';
import {
  EMPTY,
  entriesState,
  entryKey,
  isPicked,
  pickedCount,
  toggleEntries,
  toggleWord,
  type Selection,
} from '../src/lib/builderSelection.ts';
import {
  assign,
  fromSaved,
  lessonOf,
  lessonsPayload,
  lessonSizes,
  MIXED,
  NO_LESSONS,
  sentWithSavedKeys,
  setLessons,
  withSavedKeys,
} from '../src/lib/customLessons.ts';
import { deckDraftFrom, draftsToDocument, otherLanguages } from '../src/lib/importDraft.ts';
import { courseLanguages, coverageIn, coverageNote, lessonNameOf, titleOf } from '../src/lib/languages.ts';
import type { DeckDetail, KanjiEntry, VocabItem } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

const DECK = 'deck-1';
const word = (id: string, kanji: string, lesson: string | null = null): VocabItem => ({
  id,
  deck_id: DECK,
  kanji,
  tango_raw: id,
  surface: id,
  reading: id,
  segments: [],
  imi: id,
  lesson,
});

const kana: KanjiEntry = {
  kanji: '',
  kana: true,
  onyomi: [],
  kunyomi: [],
  lesson: null,
  vocab: [
    word('ano', '', 'L1'),
    word('ima', '', 'L1'),
    word('kore', '', 'L2'),
    word('sore', '', 'L2'),
    word('ii', '', 'L3'),
    word('lost', '', 'gone'),
  ],
};
const ei: KanjiEntry = { kanji: '映', onyomi: ['エイ'], kunyomi: [], lesson: 'L3', vocab: [word('eiga', '映'), word('utsuru', '映')] };
const ki: KanjiEntry = { kanji: '聞', onyomi: ['ブン'], kunyomi: [], lesson: 'L3', vocab: [word('kiku', '聞')] };
const ichi: KanjiEntry = { kanji: '一', onyomi: ['イチ'], kunyomi: [], lesson: 'L2', vocab: [word('ichi', '一')] };
const empty: KanjiEntry = { kanji: '川', onyomi: [], kunyomi: [], lesson: 'L2', vocab: [] };

const deck: Pick<DeckDetail, 'entries' | 'lessons'> = {
  entries: [ichi, empty, ei, ki, kana],
  lessons: [
    { key: 'L1', name: 'Lekce 1', kanji: [] },
    { key: 'L2', name: 'Lekce 2', kanji: ['一', '川'] },
    { key: 'L3', name: 'Lekce 3', kanji: ['映', '聞'] },
  ],
};
const full = new Map(deck.entries.map((entry) => [entryKey(entry), entry]));
const fullOf = (entry: KanjiEntry) => full.get(entryKey(entry)) ?? entry;

console.log('lessons');
const groups = lessonGroups(deck);
const byKey = new Map(groups.map((group) => [group.key, group]));
const ids = (entry: KanjiEntry | null | undefined) => (entry?.vocab ?? []).map((item) => item.id).join(',');
check(groups.map((g) => g.key).join(' ') === `L1 L2 L3 ${NO_LESSON}`, 'the lessons in order, then the words in none');
check(ids(byKey.get('L1')?.kana) === 'ano,ima', 'Lekce 1 holds only its own words without kanji');
check(ids(byKey.get('L2')?.kana) === 'kore,sore', 'Lekce 2 likewise');
check(ids(byKey.get('L3')?.kana) === 'ii', 'Lekce 3 likewise');
check(ids(byKey.get(NO_LESSON)?.kana) === 'lost', 'a word naming a lesson the deck lacks is in none');
check(byKey.get('L1')?.kanji.length === 0, 'Lekce 1 has no kanji');
check(byKey.get('L2')?.kanji.map((e) => e.kanji).join('') === '一川', 'a kanji without words still shows in its lesson');
check(byKey.get('L3')?.kanji[0] === ei, 'a kanji in one lesson stays the whole entry');

const noLessons = lessonGroups({ entries: deck.entries, lessons: [] });
check(noLessons.length === 1 && noLessons[0].kana === kana, 'a deck without lessons is one group with all of it');

console.log('ticking');
const l1 = groupEntries(byKey.get('L1')!);
let picked: Selection = toggleEntries(EMPTY, l1, fullOf);
check(entriesState(picked, l1) === 'checked', 'ticking Lekce 1 takes it all');
check(picked.sections.size === 0 && [...picked.vocabIds].sort().join(',') === 'ano,ima', '… as the two words, not the whole kana section');
check(entriesState(picked, groupEntries(byKey.get('L2')!)) === 'unchecked', 'Lekce 2 is untouched');

picked = toggleEntries(picked, l1, fullOf);
check(picked.sections.size === 0 && picked.vocabIds.size === 0, 'ticking it again takes it out');

for (const group of groups) picked = toggleEntries(picked, groupEntries(group), fullOf);
check(
  picked.vocabIds.size === 0 && picked.sections.has(entryKey(kana)) && picked.sections.has(entryKey(ei)),
  'ticking every lesson collapses into whole sections',
);
check(pickedCount(picked, kana) === kana.vocab.length, 'every word without kanji is in');

picked = toggleWord(picked, ei, ei.vocab[0]);
check(
  !picked.sections.has(entryKey(ei)) && picked.vocabIds.has('utsuru') && !picked.vocabIds.has('eiga'),
  'unticking one word of a whole kanji keeps the others, one by one',
);
picked = toggleWord(picked, ei, ei.vocab[0]);
check(picked.sections.has(entryKey(ei)) && !picked.vocabIds.has('utsuru'), 'ticking it back is the whole kanji again');

const l3 = byKey.get('L3')!;
picked = toggleEntries(picked, [l3.kana!], fullOf);
check(!isPicked(picked, kana.vocab[4]) && isPicked(picked, kana.vocab[0]), "unticking Lekce 3's words without kanji drops only its one");
check(!picked.sections.has(entryKey(kana)), '… so the kana section is no longer whole');

const partly = toggleWord(EMPTY, ei, ei.vocab[0]);
check(entriesState(partly, groupEntries(l3)) === 'partial', 'a lesson with some words in is partial');
check(entriesState(toggleEntries(partly, groupEntries(l3), fullOf), groupEntries(l3)) === 'checked', 'ticking a partial lesson fills it');
check(entriesState(EMPTY, [empty]) === 'unchecked' && toggleEntries(EMPTY, [empty], fullOf).sections.size === 0, 'a kanji without words cannot be picked');

// -- a built deck's own lessons ------------------------------------------------
console.log("\na built deck's own lessons");
let own = setLessons(NO_LESSONS, [
  { key: 'new-1', name: 'Week one' },
  { key: 'new-2', name: '  ' },
]);
own = assign(own, { kanji: ['映', '画'], words: ['chotto'] }, 'new-1');
own = assign(own, { kanji: ['画'] }, 'new-2');
check(lessonOf(own, { kanji: ['映'] }) === 'new-1' && lessonOf(own, { kanji: ['画'] }) === 'new-2', 'a kanji is in one lesson; putting it in another moves it');
check(lessonOf(own, { kanji: ['映', '画'] }) === MIXED, 'two kanji in different lessons are several');
check(lessonOf(own, { kanji: ['駅'] }) === null && lessonOf(own, {}) === null, 'a kanji in none, and nothing at all, is in none');
check(assign(own, { kanji: ['駅'] }, 'nope') === own, 'a lesson the deck does not have is refused');
own = assign(own, { words: ['chotto'] }, null);
check(lessonOf(own, { words: ['chotto'] }) === null, 'a word without kanji taken out of its lesson');
own = assign(own, { words: ['totemo', 'mou'] }, 'new-1');

const sent = lessonsPayload(own);
check(
  JSON.stringify(sent) ===
    JSON.stringify([
      { key: 'new-1', name: 'Week one', kanji: ['映'], vocab_ids: ['mou', 'totemo'] },
      { key: 'new-2', name: '2', kanji: ['画'], vocab_ids: [] },
    ]),
  'sent in order, an unnamed lesson by its number, members sorted',
);
const sizes = lessonSizes(own, { kanji: new Set(['映']), words: new Set(['totemo']) });
check(
  sizes.get('new-1')?.kanji === 1 && sizes.get('new-1')?.words === 1 && sizes.get('new-2')?.kanji === 0,
  'sizes count only what the deck has (画 and もう are not picked)',
);

const saved = [
  { key: 'k1', name: 'Week one', kanji: ['映'], vocab_ids: ['totemo'] },
  { key: 'k2', name: '2', kanji: [], vocab_ids: [] },
];
const after = withSavedKeys(own, sent, saved);
check(
  after.lessons.map((lesson) => lesson.key).join() === 'k1,k2' && lessonOf(after, { kanji: ['画'] }) === 'k2',
  "the server's keys replace the made-up ones; what is not picked keeps its lesson",
);
check(
  JSON.stringify(lessonsPayload(after)) === JSON.stringify(sentWithSavedKeys(sent, saved)),
  'what was saved, with its keys, is what the page now holds (nothing left to save)',
);
const removed = setLessons(after, after.lessons.filter((lesson) => lesson.key !== 'k1'));
check(
  lessonOf(removed, { kanji: ['映'] }) === null && lessonOf(removed, { words: ['totemo'] }) === null && lessonOf(removed, { kanji: ['画'] }) === 'k2',
  "a removed lesson's kanji and words are in none",
);
const reopened = fromSaved(saved);
check(
  lessonOf(reopened, { kanji: ['映'] }) === 'k1' && lessonOf(reopened, { words: ['totemo'] }) === 'k1' && reopened.lessons.length === 2,
  'a saved deck reopens with its lessons',
);
check(fromSaved(undefined) === NO_LESSONS && lessonsPayload(NO_LESSONS).length === 0, 'a deck without lessons sends none');

console.log('--- meanings in three languages ---');
const threeLanguages = deckDraftFrom(
  [
    {
      kanji: '水',
      imi: 'voda',
      meanings: { cs: 'voda', en: 'water', hr: 'voda' },
      vocab: [
        { tango: '水<みず>', imi: 'voda', meanings: { cs: 'voda', en: 'water' }, labels: [] },
        { tango: '水曜日<すいようび>', imi: 'středa', meanings: { cs: 'středa', en: 'Wednesday', hr: 'srijeda' }, labels: [] },
      ],
    },
  ],
  [],
  [],
  'cs',
);
check(
  otherLanguages(threeLanguages.drafts).join() === 'en,hr',
  'every language besides the primary one is found, the most used first',
);
const edited = threeLanguages.drafts.map((draft) => ({
  ...draft,
  words: draft.words.map((item) => ({ ...item, meanings: { ...item.meanings, en: 'edited' } })),
}));
const [section] = draftsToDocument(edited, 'cs');
check(
  section.meanings?.hr === 'voda' && section.vocab[1].meanings?.hr === 'srijeda' && section.vocab[1].meanings?.en === 'edited',
  'editing one language keeps the text of the others',
);

console.log('--- names and coverage ---');
const course = {
  title: 'Kurz',
  titles: { cs: 'Kurz', hr: 'Tečaj' },
  coverage: [{ language: 'cs', percent: 100 }, { language: 'hr', percent: 62.9 }],
};
check(titleOf(course, 'hr') === 'Tečaj' && titleOf(course, 'en') === 'Kurz', 'a name falls back to the primary one');
check(lessonNameOf({ name: 'Lekce 1' }, 'hr') === 'Lekce 1', "a personal deck's lesson keeps its only name");
check(
  coverageIn(course, 'hr') === 62 && coverageIn(course, 'en') === 0 && coverageIn({ coverage: [] }, 'hr') === null,
  'coverage: a percentage, 0 for a language the course does not have, none for a personal deck',
);
check(courseLanguages([course, {}, course]).join() === 'cs,hr', "the languages on offer are the courses', each once");
const say = (key: string, values: Record<string, string | number> = {}) => Object.keys(values).length ? `${key}:${Object.values(values).join('/')}` : key;
check(
  coverageNote(course, 'hr', say) === 'myDecks.coverage:language.hr/62' &&
    coverageNote(course, 'cs', say) === null &&
    coverageNote({}, 'hr', say) === null,
  'a course says how much of it is missing in a language; a complete one and a personal deck say nothing',
);

if (failures) {
  console.log(`\n${failures} check(s) failed`);
  process.exit(1);
}
console.log('\nall builder checks passed');
