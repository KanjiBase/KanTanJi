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

if (failures) {
  console.log(`\n${failures} check(s) failed`);
  process.exit(1);
}
console.log('\nall builder checks passed');
