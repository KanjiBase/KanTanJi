/**
 * Checks how far along a deck is said to be, which decks are being learned, and
 * that new words come from those alone.
 *
 *   npm run check:decks        # no server needed
 */

import { decisionOf, isCopy, orderNames, type Place } from '../src/lib/deckCopies.ts';
import { refOf } from '../src/exercises/items.ts';
import { choicesOf, NOTHING_DECIDED, toDecide, typesInUse, type AnkiPreview } from '../src/lib/ankiImport.ts';
import { classLesson, classOrder, deckProgress, sharedDecks, sortDecks } from '../src/lib/deckProgress.ts';
import {
  activeUnits, beforeStart, nextUnit, placeInOrder, suggestedStart, unitProgress, unitsOf, withActive, type Learning,
} from '../src/lib/deckUnits.ts';
import { byName } from '../src/lib/naturalOrder.ts';
import type { Schedule } from '../src/lib/schedule.ts';
import { drawableKanji, drawSet, newSet, sourcesOf, todaySet } from '../src/lib/today.ts';
import type { Classroom, DeckDetail, DeckMeta } from '../src/types/index.ts';

let failures = 0;
const same = (actual: unknown, expected: unknown, label: string) => {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  if (!ok) failures += 1;
  console.log(ok ? `  ok    ${label}` : `  FAIL  ${label}: got ${JSON.stringify(actual)}, not ${JSON.stringify(expected)}`);
};

/** A deck with a lesson for each string, whose kanji each have one word. */
const deckOf = (id: string, ...lessons: string[]): DeckDetail =>
  ({
    id,
    title: id,
    languages: ['en'],
    lessons: lessons.map((kanji, at) => ({ key: `L${at + 1}`, name: `${at + 1}`, kanji: [...kanji] })),
    entries: lessons.flatMap((kanji, at) =>
      [...kanji].map((char) => ({
        kanji: char, kunyomi: [], onyomi: [], meanings: { en: char }, lesson: `L${at + 1}`,
        vocab: [{
          id: `${id}/${char}`, kb_entity_id: char, surface: char, reading: 'あ', segments: [], imi: char,
          meanings: { en: char }, labels: [], level: 0,
        }],
      })),
    ),
  }) as unknown as DeckDetail;

const DAY = 86_400_000;
const NOW = Date.parse('2026-06-15T12:00:00Z');
/** The kanji and the words of these, remembered for so many days. */
const knowing = (kanji: string, stability = 10, daysAgo = 3): Schedule => ({
  last_cards_at: null,
  states: [...kanji]
    .flatMap((char) => [`kanji:${char}`, `word:${char}`])
    .map((item) => ({
      item, skill: 'meaning', stability, difficulty: 5, reviews: 1, lapses: 0,
      last_reviewed_at: new Date(NOW - daysAgo * DAY).toISOString(),
    })),
});

const order = deckOf('order', '一二', '三四', '五六', '七八');

console.log('how much is known');
{
  const schedule = { last_cards_at: null, states: [...knowing('一二三').states, ...knowing('四', 6.9, 1).states] };
  const progress = deckProgress(order, schedule, 'en');
  same(progress.lessons.map((lesson) => lesson.known), [1, 0.5, 0, 0], 'what is remembered for a week, by lesson');
  same(progress.known, 3 / 8, 'and in the whole deck');
  same(progress.practisedAt, NOW - DAY, 'when anything in it was last practised');
  const elsewhere = deckProgress(order, knowing('山'), 'en');
  same([elsewhere.known, elsewhere.practisedAt], [0, null], 'what is in other decks does not count');
  same(deckProgress(deckOf('none'), knowing('一'), 'en').known, 0, 'an empty deck is not known');
}

const part = (lesson: number, deck_id = 'order') => ({ deck_id, lesson: `L${lesson}` });
const whole = (deck_id: string) => ({ deck_id, lesson: null });
const library: DeckDetail = { ...order, kind: 'library' };
const own = deckOf('own', '山川');
const decks = [own, library];
const learning = (start: string | null, active: Learning['active'] = null): Learning => ({ order: { deck_id: 'order', start }, active });
const keys = (units: { key: string }[]) => units.map((unit) => unit.key).join(' ');

console.log('an order is a group of decks');
{
  same(keys(unitsOf(library)), 'order#L1 order#L2 order#L3 order#L4', 'each part of a KanjiBase order is a deck');
  same([keys(unitsOf(own)), keys(unitsOf(order)), keys(unitsOf(order, 'order'))], ['own', 'order', 'order#L1 order#L2 order#L3 order#L4'],
    'a deck of one\'s own is one, unless it is the order');
  same([[...beforeStart(library, '四')].join(''), beforeStart(library, null).size, beforeStart(library, '山').size], ['一二三', 0, 0], 'the kanji before the start');
  same(placeInOrder(deckOf('x', '五一', '六'), library), 4, 'a deck belongs where the middle of its kanji is');
  same(placeInOrder(own, library), null, 'or nowhere, sharing none');
  same(['E 2 (161-240)', 'E 10', 'E 2 (81-160)', 'e 1'].sort(byName), ['e 1', 'E 2 (81-160)', 'E 2 (161-240)', 'E 10'], 'numbers in names are numbers');
}

console.log('which decks are being learned');
{
  same(keys(activeUnits(decks, learning('四'))), 'order#L2', 'the one with the starting kanji, until the learner says');
  same(keys(activeUnits(decks, learning(null))), 'order#L1', 'the first, from the beginning');
  same(keys(activeUnits(decks, learning('四', { decks: [whole('own'), part(3), part(1), whole('gone')] }))), 'order#L1 order#L3 own',
    'those chosen: the order\'s in its sequence, then the others');
  same(withActive(decks, learning('四'), [part(3)], true), { decks: [part(2), part(3)] }, 'adding one keeps the first');
  same(withActive(decks, learning('四', { decks: [part(2), whole('gone')] }), [part(2)], false), { decks: [whole('gone')] }, 'one not on this device is left alone');
  const progress = unitProgress(unitsOf(library), learning('四'), knowing('五'), 'en');
  same([...progress.values()], [1, 0.5, 0.5, 0], 'what is before the start is known');
}

console.log('going on to the next deck');
{
  const next = (start: string | null, active: Learning['active'], known: string) =>
    nextUnit(decks, learning(start, active), knowing(known), 'en')?.key ?? null;
  same(next('三', null, ''), null, 'not while there is something to learn');
  same(next('三', null, '三四'), 'order#L3', 'once it is learned, the one after it');
  same(next('三', null, '三四五六'), 'order#L4', 'past those that are known already');
  same(next('三', { decks: [part(2), whole('own')] }, '三四'), null, 'with every deck being learned, not only the order\'s');
  same(next('七', null, '七八'), null, 'nothing after the last; what is before the start is not offered');
  same(suggestedStart(library, knowing('三四'), 'en'), '五', 'somebody with a history starts after what they know');
  same(suggestedStart(library, knowing(''), 'en'), '一', 'or at the beginning');
}

console.log('new words come from the decks being learned');
{
  const dealt = (decision: Learning, known = '') => {
    const schedule = knowing(known);
    return { sources: sourcesOf(null, decks, null, decision), schedule, language: 'en', size: 20, now: NOW, utcOffsetMinutes: 0 };
  };
  const news = (decision: Learning, known = '') => newSet(dealt(decision, known)).map((card) => refOf(card.item)).join(' ');
  const all = (decision: Learning, known = '') => todaySet({ ...dealt(decision, known), size: 100 }).map((card) => refOf(card.item));
  same(news(learning('四')), 'kanji:四 word:四', 'from the starting kanji to the end of its deck, and no further');
  same(news(learning('四', { decks: [whole('own'), part(2)] })), 'kanji:四 word:四 kanji:山 word:山 kanji:川 word:川', 'the order first, then one\'s own');
  same(news({ order: null, active: null }), '', 'nothing before the learner was asked');
  same(news({ order: { deck_id: null }, active: { decks: [whole('own')] } }), 'kanji:山 word:山 kanji:川 word:川', 'without an order, from the decks chosen');
  same(all(learning('四'), '一七山').filter((ref) => /[一七山]/.test(ref)).length, 6, 'what is known comes back from any deck');
  same(all(learning('四')).some((ref) => /[一二三]/.test(ref)), false, 'what is before the start is never new');
  same(drawSet(dealt(learning('四'))).map((card) => card.item.id).join(''), '四', 'nor to be drawn');
  same(drawableKanji(dealt(learning('四'))).join(''), '三四', 'how every kanji of the deck being learned is written is kept, before its start too');
  same(drawableKanji(dealt(learning('四', { decks: [part(2), whole('own')] }))).join(''), '三四山川', 'and of every other deck being learned');
  same(drawableKanji(dealt({ order: null, active: null })).join(''), '', 'but not of decks only looked things up in');
}

console.log('a learner who comes from Anki in the middle of the order');
{
  // 9 decks; the 3rd and the 4th are known, and learning starts with the first kanji of the 5th.
  const parts = ['一二', '数多', '星室', '丁世', '整旅', '葉薬', '不争', '念愛', '芽英'];
  const kanjibase = { ...deckOf('kb', ...parts), kind: 'library' } as DeckDetail;
  const copy = deckOf('Elementary 2 (161-240)', '星室');
  const schedule = knowing('星室丁世');
  same(suggestedStart(kanjibase, schedule, 'en'), '整', 'the start offered is after what Anki knew');
  const decision: Learning = { order: { deck_id: 'kb', start: '整' }, active: null };
  const sources = sourcesOf(null, [copy, kanjibase], null, decision);
  const cards = newSet({ sources, schedule, language: 'en', size: 10, now: NOW, utcOffsetMinutes: 0 });
  same(cards.map((card) => refOf(card.item)), ['kanji:整', 'word:整', 'kanji:旅', 'word:旅'], 'and new words are from there, never 一');
}

console.log('a class goes by its own order');
{
  const study = (fields: object) => ({ deck_id: 'order', title: '', lesson_keys: null, characters: null, available: true, ...fields });
  const room = (fields: object) => ({ id: 'c', studies: [], deck_ids: [], ...fields }) as unknown as Classroom;
  same(classLesson(room({ current: [study({ lesson_keys: ['L2'] })] }), order), 'L2', 'at the lessons of its unit');
  same(classLesson(room({ current: [study({ characters: ['五'] })] }), order), 'L3', 'or at the lesson of its kanji');
  same(classOrder(room({ ordering: { deck_id: 'x', title: '' }, studies: [study({})] })), 'x', 'its ordering');
  same([classOrder(room({ studies: [study({})] })), classOrder(room({}))], ['order', null], 'else what it studies');
}

console.log('lists');
{
  const meta = (id: string, fields: object = {}) => ({ id, title: id, kind: 'personal', is_owner: false, ...fields }) as DeckMeta;
  const rooms = [{ id: 'c', deck_ids: ['theirs'], studies: [] }] as unknown as Classroom[];
  const decks = [meta('mine', { is_owner: true }), meta('course', { kind: 'library' }), meta('theirs'), meta('stray')];
  same(
    sharedDecks(decks, rooms).map((group) => [group.kanjibase, group.classroom?.id ?? null, group.decks.map((deck) => deck.id)]),
    [[true, null, ['course']], [false, 'c', ['theirs']], [false, null, ['stray']]],
    'shared decks by where they come from, without the learner’s own',
  );
  const row = (title: string, known: number, practisedAt: number | null) => ({ title, progress: { known, practisedAt, lessons: [] } });
  const rows = [row('b', 0.1, 5), row('a', 0.9, null), { title: 'c', progress: null }];
  const sorted = (sort: 'practised' | 'progress' | 'name') => sortDecks(rows, sort).map((one) => one.title).join('');
  same([sorted('practised'), sorted('progress'), sorted('name')], ['bac', 'abc', 'abc'], 'sorted by practice, progress or name');
  const placed = [{ ...row('x', 0, null), place: null }, { ...row('b 10', 0, null), place: 5 }, { ...row('b 9', 0, null), place: 5 }, { ...row('z', 0, null), place: 0 }];
  same(sortDecks(placed, 'order').map((one) => one.title), ['z', 'b 9', 'b 10', 'x'], 'or by their place in the order, those without one last');
}

console.log('what is taken from Anki');
{
  const counts = { recognised: 1, unsure: 0, own: 0, incomplete: 0, phrases: 0, blank: 0, other: 0 };
  const deck = (name: string, suggested: 'progress' | 'deck' | 'skip') =>
    ({ name, notes: 1, reviews: 0, all_reviews: 0, counts, suggested, note_types: [name] });
  const found: AnkiPreview = {
    decks: [deck('A::B', 'deck'), deck('C', 'progress'), deck('D', 'skip')],
    unsure: ['A::B', 'D'].map((name) => ({ note: name, deck: name, surface: '', reading: '', meaning: '', candidates: [] })),
    note_types: ['A::B', 'D'].map((id) => ({ id, name: id, fields: {}, chosen: {} })),
    has_reviews: true,
  };
  same(choicesOf(found, NOTHING_DECIDED, 'en').decks, { 'A::B': { action: 'deck', title: 'A · B', language: 'en' }, C: { action: 'progress' }, D: { action: 'skip' } }, 'as suggested, unless decided otherwise');
  const decided = { ...NOTHING_DECIDED, actions: { 'A::B': 'skip', D: 'deck' }, titles: { D: ' Mine ' }, languages: { D: 'cs' } } as const;
  same(choicesOf(found, decided, 'en').decks.D, { action: 'deck', title: 'Mine', language: 'cs' }, 'under the name and in the language it is given');
  same([toDecide(found, decided).map((one) => one.note), typesInUse(found, decided).map((one) => one.id)], [['D'], ['D']], 'nothing is asked about a deck left out');
}

console.log('copies of KanjiBase’s decks');
{
  const word = (surface: string, kb?: string) => ({ id: `row-${surface}`, surface, reading: surface, kb_entity_id: kb ?? null });
  const deck = (kind: string, ...words: object[]) => ({ id: kind, kind, entries: [{ kanji: 'x', vocab: words }] }) as unknown as DeckDetail;
  const kana = [...'あいうえおかきくけこ'];
  const names = orderNames([deck('library', ...kana.map((one, at) => word(one, `kb${at}`))), deck('personal', word('ん'))]);
  same([names.length, isCopy(deck('personal', ...kana.map((one, at) => word(one, `kb${at}`))), names)], [1, true], 'one with the same words, by their KanjiBase names');
  same(isCopy(deck('personal', ...kana.slice(0, 9).map((one) => word(one)), word('ん')), names), true, 'or as they are written, nine of ten');
  same(isCopy(deck('personal', ...kana.slice(0, 8).map((one) => word(one)), word('ん'), word('を')), names), false, 'not with less');
  same([isCopy(deck('personal'), names), isCopy(deck('personal', word('あ', 'other')), names)], [false, false], 'nor an empty one, or another word written the same');

  const extras = ['a', 'b', 'c', 'd'].map((id) => ({ id, surface: id, reading: id, meanings: {}, linked: false }));
  const places: Record<string, Place> = { a: { to: 'new' }, b: { to: 'deck' }, c: { to: 'drop' } };
  const to = { newTitle: ' New ', deckId: 'mine' };
  same(decisionOf(extras, places, to), null, 'nothing is sent while a word has no place');
  same(
    decisionOf(extras, { ...places, d: { to: 'link', id: 'kb', name: '' } }, to),
    { move: [{ word_ids: ['a'], to_deck: null, new_title: 'New' }, { word_ids: ['b'], to_deck: 'mine', new_title: '' }], link: [{ word_id: 'd', kb_entity_id: 'kb' }], drop: ['c'] },
    'then each goes where it was put',
  );
  same([decisionOf(extras.slice(0, 1), places, { ...to, newTitle: ' ' }), decisionOf(extras.slice(0, 2), places, { ...to, deckId: null })], [null, null], 'and not without a name or a deck');
}

console.log(failures ? `\n${failures} FAILED` : '\ndecks check: PASS');
process.exitCode = failures ? 1 : 0;
