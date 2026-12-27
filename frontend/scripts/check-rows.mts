/**
 * Checks a deck's words and kanji as rows: sorted, filtered, and many changed
 * at once.
 *
 *   npm run check:rows        # no server needed
 */

import { readingOfTango, surfaceOfTango } from '../src/lib/words.ts';
import {
  addWord, changeDrafts, changeWord, deckRows, draftKanjiRows, draftWordRows, filterRows, knowledgeOf, missingKanji, putWords, removeWords, sortRows, tagWords,
  type EntryRow, type SortBy,
} from '../src/lib/deckRows.ts';
import { deckDraftFrom, draftsToDocument, newWord, type DeckDraft } from '../src/lib/importDraft.ts';
import { decksReplaced } from '../src/lib/preferences.ts';
import type { DeckDetail } from '../src/types/index.ts';

let failures = 0;
const same = (actual: unknown, expected: unknown, label: string) => {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  if (!ok) failures += 1;
  console.log(ok ? `  ok    ${label}` : `  FAIL  ${label}: got ${JSON.stringify(actual)}, not ${JSON.stringify(expected)}`);
};

const draft: DeckDraft = deckDraftFrom(
  [
    { kanji: '山', imi: 'hora', lesson: 'b', vocab: [{ id: 'w1', tango: '山<やま>', imi: 'hora', labels: ['x'], kb_entity_id: 'kb1' }, { id: 'w2', tango: '<火山><かざん>', imi: 'sopka' }] },
    { kanji: '川', lesson: 'a', vocab: [{ id: 'w3', tango: '川<かわ>', imi: 'řeka', labels: ['x', 'y'] }] },
    { kanji: '', vocab: [{ id: 'w4', tango: 'それ', imi: 'to', lesson: 'a' }, { id: 'w5', tango: 'あれ', imi: '' }] },
  ],
  [],
  [{ key: 'a', name: '10' }, { key: 'b', name: '' }],
);
const schedule = {
  last_cards_at: null,
  states: [
    { item: 'word:kb1', skill: 'meaning', stability: 100, difficulty: 5, reviews: 1, lapses: 0, last_reviewed_at: '2026-01-01T00:00:00Z' },
    { item: 'word:kb1', skill: 'reading', stability: 1, difficulty: 5, reviews: 1, lapses: 0, last_reviewed_at: '2026-02-01T00:00:00Z' },
    { item: 'word:w3', skill: 'meaning', stability: 3, difficulty: 5, reviews: 1, lapses: 0, last_reviewed_at: '2026-03-01T00:00:00Z' },
  ],
};
const known = knowledgeOf(schedule as never);
const rows = draftWordRows(draft, known);
const names = (some: readonly EntryRow[]) => some.map((row) => row.title).join(' ');
const id = (title: string, value = draft) => draftWordRows(value, known).find((row) => row.title === title)!.key;
const ids = (...titles: string[]) => new Set(titles.map((title) => id(title)));

console.log('rows');
same(names(rows), '山 火山 川 それ あれ', 'one for each word, as the deck has them');
same(['一<いち>年<ねん>生<せい>', '<火山><かざん>の', 'それ', '食<た>べる'].map((one) => [surfaceOfTango(one), readingOfTango(one)]), [['一年生', 'いちねんせい'], ['火山の', 'かざんの'], ['それ', 'それ'], ['食べる', 'たべる']], 'the word and its reading, out of the furigana');
same(['防＜ふせ＞ぐ', '単＜たん＞純＜じゅん＞', '＜大人＞＜おとな＞', '関《かん》する'].map((one) => [surfaceOfTango(one), readingOfTango(one)]), [['防ぐ', 'ふせぐ'], ['単純', 'たんじゅん'], ['大人', 'おとな'], ['関する', 'かんする']], 'in full-width brackets too');
same(rows.map((row) => row.part), ['2', '2', '10', '10', ''], 'a word with kanji is in the lesson of its kanji, one without in its own');
same([rows[0].level, rows[0].lastAt, rows[1].level], [4, '2026-02-01T00:00:00Z', null], 'known as in the skill known best, practised when it last was');
same(rows.map((row) => row.kanjibase), [true, false, false, false, false], 'which are KanjiBase’s');
same(rows.filter((row) => row.flagged).map((row) => row.title), ['あれ'], 'one without a meaning stands out');
same(draftKanjiRows(draft, new Map(), known).map((row) => [row.title, row.kanji, row.meaning]), [['山', '山 火山', 'hora'], ['川', '川', '']], 'kanji with their words');

console.log('sorting');
const sorted = (by: SortBy, down = false) => names(sortRows(rows, { by, down }));
same(sorted('place', true), 'あれ それ 川 火山 山', 'the other way round');
same(sorted('part'), '川 それ 山 火山 あれ', 'lessons in the deck’s order, not by name, and none last');
same(sorted('part', true), '山 火山 川 それ あれ', 'none last the other way too');
same(sorted('level'), '川 山 火山 それ あれ', 'what was never practised after what is known least');
same(sorted('last', true), '川 山 火山 それ あれ', 'the last practised first');
same(sorted('meaning'), '山 川 火山 それ あれ', 'by meaning, in the alphabet');

console.log('finding');
const found = (query: string, filter: Parameters<typeof filterRows>[2] = 'all') => names(filterRows(rows, query, filter, (tag) => `štítek ${tag}`));
same([found('かざ'), found('ŘEKA'), found('štítek y'), found('10')], ['火山', '川', '川', '川 それ'], 'by reading, meaning, tag or lesson');
same([found('', 'new'), found('', 'mine'), found('', 'flagged')], ['火山 それ あれ', '火山 川 それ あれ', 'あれ'], 'only some of them');

console.log('changing many');
same(names(draftWordRows(removeWords(draft, ids('川', 'それ')), known)), '山 火山 あれ', 'deleted');
same(removeWords(draft, ids('川')).drafts.map((one) => one.kanji), ['山', ''], 'a kanji goes with its last word');
same(draftWordRows(tagWords(draft, ids('山', '火山'), ['n'], ['x']), known).map((row) => row.tags.join()), ['n', 'n', 'x,y', '', ''], 'tags given and taken');
same(draftWordRows(putWords(draft, ids('火山', 'あれ'), 'a'), known).map((row) => row.part), ['10', '10', '10', '10', '10'], 'into a lesson: with kanji, all the words of the kanji');
same(draftWordRows(changeWord(draft, id('それ'), { imi: 'tamto' }), known)[3].meaning, 'tamto', 'one word changed');
same(draftWordRows(changeDrafts(draft, new Set([draft.drafts[0].id]), (one) => ({ ...one, leftOut: true })), known).length, 3, 'words of a kanji left out are not shown');

console.log('adding');
const word = (tango: string) => ({ ...newWord(), tango, imi: 'x' });
same([missingKanji(draft, '川<かわ>原<ら>'), missingKanji(draft, '花<はな>'), missingKanji(draft, 'これ')], [null, '花', null], 'a new section only for a kanji the deck lacks');
same(addWord(draft, word('<原川><はらかわ>')).drafts.map((one) => one.words.length), [2, 2, 2], 'under the kanji the deck has');
const added = addWord(draft, word('花<はな>'));
same(added.drafts.map((one) => one.kanji), ['山', '川', '花', ''], 'or a new one, before the words without kanji');
same(draftsToDocument(added.drafts, 'cs').find((one) => one.kanji === '花')?.vocab.map((one) => one.tango), ['花<はな>'], 'which is what is saved');

console.log('a deck to look at');
const deck = {
  id: 'd', title: 'd', kind: 'library', lessons: [{ key: 'a', name: 'A', kanji: ['山'] }, { key: 'b', name: 'B', kanji: ['川'] }],
  entries: ['山', '川'].map((kanji, at) => ({ kanji, onyomi: [], kunyomi: [], lesson: 'ab'[at], vocab: [{ id: kanji, surface: kanji, reading: 'x', imi: 'm', labels: [], kb_entity_id: `kb${at + 1}` }] })),
} as unknown as DeckDetail;
same([deckRows(deck, null, null, known), deckRows(deck, 'b', null, known)].map((one) => [names(one.words), names(one.kanji)]), [['山 川', '山 川'], ['川', '川']], 'all of it, or one lesson');
same(deckRows(deck, null, null, known).words[0].level, 4, 'known by its KanjiBase name');

console.log('merged decks');
const ref = (deck_id: string, lesson: string | null = null) => ({ deck_id, lesson });
same(decksReplaced([ref('x'), ref('b', 'L1'), ref('a')], ['a', 'b'], [ref('a')]), [ref('x'), ref('a')], 'what named either names the one they became, once');
same(decksReplaced([ref('x')], ['a', 'b'], [ref('a')]), [ref('x')], 'and nothing else changes');
same(decksReplaced([ref('o', '2'), ref('a')], ['a'], [ref('o', '1'), ref('o', '2')]), [ref('o', '2'), ref('o', '1')], 'one that became several names them, each once');

console.log(failures ? `\n${failures} FAILED` : '\nrows check: PASS');
process.exitCode = failures ? 1 : 0;
