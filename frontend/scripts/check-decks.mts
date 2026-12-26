/**
 * Checks how far along a deck is said to be, and where the learner stands in
 * the order they follow.
 *
 *   npm run check:decks        # no server needed
 */

import { refOf } from '../src/exercises/items.ts';
import { choicesOf, NOTHING_DECIDED, toDecide, typesInUse, type AnkiPreview } from '../src/lib/ankiImport.ts';
import {
  classLesson, classOrder, currentLesson, deckProgress, following, kanjiBehind, sharedDecks, sortDecks,
} from '../src/lib/deckProgress.ts';
import type { Schedule } from '../src/lib/schedule.ts';
import { newSet, sourcesOf } from '../src/lib/today.ts';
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

console.log('where the learner is');
{
  const at = (known: number[], from?: string) =>
    currentLesson(known.map((share, index) => ({ key: `L${index + 1}`, known: share })), from);
  same(at([0, 0, 0]), 'L1', 'at the beginning');
  same(at([1, 0.8, 0.5]), 'L3', 'after what is known, a few stubborn words aside');
  same(at([0, 0, 1, 0]), 'L4', 'after the last known lesson: what comes before it was learned elsewhere');
  same(at([0, 1, 0, 0], 'L1'), 'L1', 'unless told where to start');
  same(at([1, 1, 0, 0], 'L1'), 'L3', 'and on from there');
  same(at([0, 1, 0], 'gone'), 'L3', 'a lesson that is gone says nothing');
  same(at([1, 1]), null, 'past the last one');
  same([[...kanjiBehind(order, 'L3')].join(''), kanjiBehind(order, null).size], ['一二三四', 8], 'the kanji before it are behind');
}

console.log('new cards follow the order');
{
  const decks = [deckOf('other', '山川'), order];
  const schedule = knowing('一二');
  const news = (choice: { deck_id: string | null; lesson?: string } | null) =>
    newSet({
      sources: sourcesOf(null, decks, { deck_id: 'other' }, null, following(decks, schedule, choice, 'en')),
      schedule, language: 'en', size: 5, now: NOW, utcOffsetMinutes: 0,
    })
      .map((card) => refOf(card.item))
      .slice(0, 2);
  same(news({ deck_id: 'order' }), ['kanji:三', 'word:三'], 'from the lesson the learner is at, not the deck practised last');
  same(news({ deck_id: 'order', lesson: 'L4' }), ['kanji:七', 'word:七'], 'or the one they start from');
  same(news(null), ['kanji:山', 'word:山'], 'without an order, the deck practised last');
  same(news({ deck_id: null }), ['kanji:山', 'word:山'], 'also when none is followed on purpose');
  same(news({ deck_id: 'gone' }), ['kanji:山', 'word:山'], 'or the one followed is gone');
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

console.log(failures ? `\n${failures} FAILED` : '\ndecks check: PASS');
process.exitCode = failures ? 1 : 0;
