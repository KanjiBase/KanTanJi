/**
 * Checks what a selected or typed text becomes on its way into a deck.
 *
 *   npm run check:words        # no server needed
 */

import { analyzeOffline } from '../src/offline/analyzer.ts';
import { cleanText, findInDecks, isPassage, meaningToSend, ownDecks, surfaceOfTango, tangoOf, targetDecks, wordProblem, wordsOf } from '../src/lib/words.ts';
import { offerText, takeTexts, textOfLink } from '../src/lib/incomingText.ts';
import { readFileSync } from 'node:fs';

import { parseRich, parseTango } from '../src/lib/furigana.ts';
import { written, writtenWord } from '../src/lib/script.ts';
import type { DeckDetail, DeckMeta } from '../src/types/index.ts';

let failures = 0;
function same(actual: unknown, expected: unknown, label: string): void {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  if (!ok) failures += 1;
  console.log(ok ? `  ok    ${label}` : `  FAIL  ${label}: got ${JSON.stringify(actual)}, not ${JSON.stringify(expected)}`);
}

console.log('--- a selected text ---');
same(cleanText(' 「学校」。\n'), '学校', 'what surrounded the word goes');
same(cleanText('あ'.repeat(9000)).length, 500, 'a whole page is cut');
same(isPassage('食べ物'), false, 'a word is a word');
same(isPassage('クリスマスツリー'), false, 'a long one in one script too');
same(isPassage('学校に行く。'), true, 'a sentence is not');
same(isPassage('本を読む'), true, 'nor is one with an object');
same(isPassage('友だちと学校に行った'), true, 'nor a long one without a full stop');

console.log('--- a text from another app ---');
same(textOfLink('kantanji://addWord?text=%E5%AD%A6%E6%A0%A1%20%2B%26'), '学校 +&', 'is read from the link');
same(textOfLink('kantanji://addword?from=x&text=a'), 'a', 'however the system writes the link');
same(textOfLink(`kantanji://addWord?text=${'a'.repeat(9000)}`)?.length, 500, 'is cut');
same(
  ['kantanji://addWord?text=%E5%', 'kantanji://addWord?text=', 'kantanji://garden?text=a', 'https://x/addWord?text=a', null].map(textOfLink),
  [null, null, null, null, null], 'and nothing else is a text',
);
{
  const taken: string[] = [];
  offerText('one');
  const stop = takeTexts((text) => taken.push(text));
  offerText('two');
  stop();
  same(taken, ['one', 'two'], 'is held until the page takes it, then goes straight there');
  const next: string[] = [];
  takeTexts((text) => next.push(text))();
  same(next, [], 'and is taken once');
}

console.log('--- its furigana ---');
same(tangoOf('食べる', 'たべる'), '食<た>べる', 'the kana of the word is taken off the reading');
same(tangoOf('学校', 'がっこう'), '<学校><がっこう>', 'a run of kanji is read as one');
same(tangoOf('取り引き', 'とりひき'), '取<と>り引<ひ>き', 'each run gets its own');
same(tangoOf('人々', 'ひとびと'), '<人々><ひとびと>', 'a repeated kanji is read with the one before it');
same(tangoOf('消しゴム', 'けしごむ'), '消<け>しゴム', 'katakana in the word matches hiragana typed');
same(tangoOf('食べる', 'くう'), '<食べる><くう>', 'a reading that does not fit goes over the whole word');
same(tangoOf('テレビ', ''), 'テレビ', 'a word in kana needs none');
same(['食<た>べる', '<学校><がっこう>', '取<と>り引<ひ>き', 'テレビ'].map(surfaceOfTango), ['食べる', '学校', '取り引き', 'テレビ'], 'and off again');

console.log('--- what is missing ---');
same(wordProblem('', '', 'x'), 'word', 'a word');
same(wordProblem('学校', '', 'škola'), 'reading', 'its reading');
same(wordProblem('学校', 'gakkou', 'škola'), 'reading', 'in kana');
same(wordProblem('学校', 'がっこう', ' '), 'meaning', 'its meaning');
same(wordProblem('テレビ', '', 'televize'), null, 'kana reads itself');

const word = (surface: string, reading: string, extra = {}) => ({
  id: surface, surface, reading, tango_raw: `<${surface}><${reading}>`, imi: 'x', meanings: { cs: 'x' }, position: 0,
  segments: [{ text: surface, ruby: reading }], library: true, kb_entity_id: `kb-${surface}`, ...extra,
});
const decks = [
  { id: 'course', entries: [{ kanji: '学', vocab: [word('学校', 'がっこう'), word('私', 'わたし', { library: false })] }] },
  { id: 'other', entries: [{ kanji: '校', vocab: [word('学校', 'がっこう')] }] },
] as unknown as DeckDetail[];

console.log('--- the words of a passage ---');
same(wordsOf(analyzeOffline('学校と火山と学校', decks, 'cs')), ['学校', '火山'], 'known words and unknown kanji, each once');

console.log('--- matching without a connection ---');
same(findInDecks('がっこう', decks).map((one) => one.kb_entity_id), ['kb-学校'], 'by reading, each word once');
same(findInDecks('私', decks), [], "a learner's own text is not KanjiBase's");
same(findInDecks('学', decks), [], 'only the whole word');

console.log('--- whose meaning ---');
{
  const [czech] = findInDecks('学校', decks);
  same(meaningToSend('school', 'en', null), { language: 'en', text: 'school' }, "the learner's");
  same(meaningToSend('mine', 'cs', czech), { language: 'cs', text: 'x' }, "KanjiBase's, once its word is taken");
  same(meaningToSend('school', 'en', czech), { language: 'en', text: 'school' }, "the learner's where KanjiBase has none in their language");
  same(meaningToSend('', 'en', czech), { language: 'cs', text: 'x' }, 'never one language passed off as another');
  same(meaningToSend(' ', 'en', null), null, 'none at all is not a word yet');
}

console.log('--- decks that take words ---');
{
  const deck = (id: string, kind: string, is_owner: boolean) => ({ id, title: id, kind, is_owner }) as DeckMeta;
  const all = [deck('mine', 'personal', true), deck('shared', 'personal', false), deck('course', 'library', false), deck('built', 'custom', true)];
  same(ownDecks(all).map((one) => one.id), ['mine'], 'own ones that hold words themselves');
  const queued = [
    { deck_id: 'mine' }, { deck_id: 'new', new_deck_title: 'My words' }, { deck_id: 'new', new_deck_title: 'My words' },
  ];
  same(targetDecks(all, queued), [
    { id: 'mine', title: 'mine', isNew: false }, { id: 'new', title: 'My words', isNew: true },
  ], 'and one waiting to be made, once');
  same(targetDecks([...all, deck('new', 'personal', true)], queued).map((one) => one.isNew), [false, false], 'until it is there');
}

{
  // How words are written for the learner: kanji, the kanji they know, or kana.
  const word = [{ text: '単', ruby: 'たん' }, { text: '純', ruby: 'じゅん' }, { text: 'な', ruby: null }];
  const known = new Set(['単']);
  const text = (segments: { text: string }[]) => segments.map((one) => one.text).join('');
  same(written(word, 'kanji', known), word, 'always in kanji: as it is');
  same(text(written(word, 'learnt', known)), '単じゅんな', 'in the kanji known: the others in kana');
  same(text(written(word, 'kana', known)), 'たんじゅんな', 'in kana: no kanji left');
  same(written(word, 'learnt', new Set(['単', '純'])) === word, true, 'nothing to change, the same parts');
  same(text(written([{ text: '日本', ruby: null }], 'kana', known)), '日本', 'without furigana there is no kana to show');
  const tale = [{ text: 'お', ruby: null }, { text: '伽噺', ruby: 'とぎばなし' }];
  same(written(tale, 'kana', known), [{ text: 'おとぎばなし', ruby: null, spans: [{ text: 'お', standIn: false }, { text: 'とぎばなし', standIn: true }] }], 'kana joined into one word, so a line cannot break inside it, saying which stand in for kanji');
  same(written(word, 'learnt', known).map((one) => one.ruby), ['たん', null], 'a known kanji keeps its furigana');
  same([writtenWord('単純', 'たんじゅん', 'learnt', known), writtenWord('単', 'たん', 'learnt', known), writtenWord('テレビ', 'てれび', 'kana', known)], ['たんじゅん', '単', 'テレビ'], 'a word as plain text: kanji only when every one is allowed');
}

console.log('--- furigana markup, as the server reads it (data/furigana-fixtures.json) ---');
{
  const fixtures = JSON.parse(readFileSync(new URL('../../data/furigana-fixtures.json', import.meta.url), 'utf8')) as {
    tango: { markup: string; segments: { text: string; ruby: string | null }[] }[];
  };
  for (const { markup, segments } of fixtures.tango) same(parseTango(markup), segments, `reads ${markup || '(empty)'}`);
  same(parseRich('škola, 学校<がっこう> v Tokiu'), [{ text: 'škola, ', ruby: null }, { text: '学校', ruby: 'がっこう' }, { text: ' v Tokiu', ruby: null }], 'a note with furigana in it');
  same(parseRich('a <b> c, 漢<i>, <よみ>'), [{ text: 'a <b> c, 漢<i>, <よみ>', ruby: null }], 'but brackets that are not a reading after kanji stay as written');
  same(parseRich('＜一日＞＜ついたち＞は'), [{ text: '一日', ruby: 'ついたち' }, { text: 'は', ruby: null }], 'and an explicit group is read');
}

console.log(failures === 0 ? '\nAll checks passed.' : `\n${failures} check(s) failed.`);
process.exit(failures === 0 ? 0 : 1);
