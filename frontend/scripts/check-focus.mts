/**
 * Checks what studying for a class means on the device, and how a remembered
 * choice is kept and handed in.
 *
 *   npm run check:focus        # no server needed
 */

import { classDecks, focusedClass, pickedLessons, startingDeck, studyOf } from '../src/lib/focus.ts';
import { legacyPracticeChoice, withDeckChoice, type PracticeChoice } from '../src/lib/preferences.ts';
import { draftOf, draftProblem, isWaiting, lessonsGone, moved, partsDone, unitToSave } from '../src/lib/curriculum.ts';
import { copyToSave, dateIssues, datesOf, type CopyPlan } from '../src/lib/copyClass.ts';
import { inputWhen, isDay } from '../src/lib/when.ts';
import { readStored, store, takePulled } from '../src/offline/preferenceStore.ts';
import { syncTurns, type SyncRequest } from '../src/offline/syncTurns.ts';
import { memoryStore } from '../src/offline/store/memory.ts';
import type { ClassUnit, Classroom, DeckMeta, UnitItem } from '../src/types/index.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}
const same = (actual: unknown, expected: unknown, label: string) => {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  check(ok, ok ? label : `${label}: got ${JSON.stringify(actual)}, not ${JSON.stringify(expected)}`);
};

const room = (id: string, fields: Partial<Classroom> = {}): Classroom => ({
  id, name: id, description: '', teacher_id: 't', teacher_name: 'T', join_code: null, archived: false,
  member_count: 0, assignment_count: 0, studies: [], deck_ids: [], created_at: '', ...fields,
});
const study = (deck_id: string, lesson_keys: string[] | null = null) => ({
  deck_id, title: deck_id, lesson_keys, available: true,
});
const deck = (id: string) => ({ id, title: id }) as DeckMeta;

console.log('--- which class ---');
const [a, b, old] = [room('a'), room('b'), room('old', { archived: true })];
same(focusedClass([a], null), null, 'never entered: all my study, even with one class');
same(focusedClass([], null), null, 'no class: all my study');
same(focusedClass([a], { classroom_id: null }), null, 'all my study, chosen on purpose, is kept');
same(focusedClass([a, b], { classroom_id: 'b' })?.id, 'b', 'the chosen class');
same(focusedClass([a, old], { classroom_id: 'old' })?.id, 'old', 'an archived class can still be chosen');
same(focusedClass([a], { classroom_id: 'left' }), null, 'a class since left: as if none was entered');

console.log('--- its decks ---');
const studying = room('c', { studies: [study('two'), study('one', ['5']), study('gone')], deck_ids: ['shared', 'one'] });
const decks = ['one', 'two', 'three', 'shared'].map(deck);
same(classDecks(decks, studying).map((d) => d.id), ['two', 'one', 'shared'], 'studied in order, then shared, each once');
const offered = classDecks(decks, studying);
same(startingDeck(offered, null)?.id, 'two', 'opens on the first one studied');
same(startingDeck(offered, { deck_id: 'shared' })?.id, 'shared', 'or on the one picked last');
same(startingDeck(offered, { deck_id: 'three' })?.id, 'two', 'but not on one that is not the class’s');
same(startingDeck([], null), null, 'no decks, nothing to open');
same(studyOf(studying, 'one')?.lesson_keys, ['5'], 'what it covers of a deck');
same([studyOf(studying, 'shared'), studyOf(null, 'one')], [null, null], 'nothing for a deck only shared, or without a class');

console.log('--- its lessons ---');
const known = new Set(['1', '2', '3', '4', '5']);
const covers = (keys: string[] | null) => study('d', keys);
same(pickedLessons(covers(['1', '2', '3', '4', '5']), null, known).lessons, ['1', '2', '3', '4', '5'], 'covers 1-5: 1-5');
same(pickedLessons(covers(['5']), null, known).lessons, ['5'], 'covers only 5: only 5');
same(pickedLessons(covers(null), null, known), { lessons: [], gone: false }, 'the whole deck: none singled out');
const own = { lessons: ['2'], class_lessons: ['5', '4'], at: 1 };
same(pickedLessons(covers(['4', '5']), own, known).lessons, ['2'], 'their own pick stays while the class covers the same');
same(pickedLessons(covers(['5']), own, known).lessons, ['5'], 'and gives way once the teacher changes it');
same(pickedLessons(covers(['5']), { lessons: [], class_lessons: ['5'], at: 1 }, known).lessons, [], 'all lessons is a pick too');
same(pickedLessons(covers(['5']), { tags: ['n5'], at: 1 }, known).lessons, ['5'], 'picking tags alone is not picking lessons');
same(pickedLessons(null, own, known).lessons, ['2'], 'without a class, just what was picked');
same(pickedLessons(covers(['5', '9']), null, known), { lessons: ['5'], gone: false }, 'a lesson the deck lost is left out');
same(pickedLessons(covers(['9']), null, known), { lessons: [], gone: true }, 'all of them lost is told apart from the whole deck');

console.log('--- where the class is ---');
const under = room('u', {
  studies: [study('one', ['1', '2']), study('two', ['1', '2', '3'])],
  current: [study('two', ['3'])],
  deck_ids: ['shared'],
});
same(classDecks(decks, under).map((d) => d.id), ['two', 'one', 'shared'], 'the deck of its unit first, each once');
same(studyOf(under, 'two')?.lesson_keys, ['3'], 'starting on that unit’s lessons');
same(studyOf(under, 'one')?.lesson_keys, ['1', '2'], 'and in another deck on all it has opened');

console.log('--- editing a unit ---');
const item = (fields: Partial<UnitItem>): UnitItem => ({
  id: 'i', kind: 'note', title: '', deck_id: null, lesson_keys: null, available: true,
  assignment_id: null, test_id: null, due_at: null, text: '', url: null, ...fields,
});
const unit = (id: string, fields: Partial<ClassUnit> = {}): ClassUnit => ({
  id, title: id, opening: 'now', opens_at: null, is_open: true, is_current: false, items: [], ...fields,
});
const draft = draftOf(
  unit('Week 1', {
    items: [
      item({ kind: 'lessons', deck_id: 'a', lesson_keys: ['1', '9'] }),
      item({ kind: 'lessons', deck_id: 'b' }),
      item({ kind: 'homework', assignment_id: 'h', title: 'Reading' }),
      item({ title: ' Book ', url: 'example.org/24' }),
    ],
  }),
);
same(moved(['a', 'b', 'c'], 1, -1), ['b', 'a', 'c'], 'one moves up');
same(moved(['a', 'b', 'c'], 2, 1), ['a', 'b', 'c'], 'the last cannot move down');
same(
  unitToSave(draft, { a: known }).items,
  [
    { kind: 'lessons', deck_id: 'a', lesson_keys: ['1'] },
    { kind: 'lessons', deck_id: 'b', lesson_keys: null },
    { kind: 'homework', assignment_id: 'h' },
    { kind: 'note', title: 'Book', text: '', url: 'https://example.org/24' },
  ],
  'a lesson the deck lost is not sent, the whole deck is null, and a link gets its https',
);
const lessonsSent = (keys: string[]) => unitToSave({ ...draft, items: [{ ...draft.items[0], lesson_keys: keys }] }, {}).items[0].lesson_keys;
same(lessonsSent(['1', '9']), ['1', '9'], 'an unread deck keeps what it had');
same([lessonsGone(['9'], known), lessonsGone([], known), lessonsGone(['9'], null)], [true, false, false], 'lessons all gone are not the whole deck, and not judged before the deck is read');
const problem = (fields: Partial<typeof draft>) => draftProblem({ ...draft, ...fields }, { a: known });
same(problem({}), null, 'nothing wrong with it');
same(problem({ title: ' ' }), 'title', 'it needs a title');
same([problem({ opening: 'at' }), problem({ opening: 'at', opens_at: 'soon' })], ['when', 'when'], 'and a date when it opens at one');
same(problem({ items: draftOf(unit('x', { items: [item({})] })).items }), 'note', 'a note says something');
same(problem({ items: draftOf(unit('x', { items: [item({ url: 'javascript:alert(1)' })] })).items }), 'link', 'a link goes to the web');
same(problem({ items: draftOf(unit('x', { items: [item({ kind: 'lessons', deck_id: 'a', lesson_keys: ['9'] })] })).items }), 'lessons', 'lessons all gone are settled first');

console.log('--- work nobody can start yet ---');
const plans = [
  { classroom_id: 'a', next_opening_at: null, units: [unit('later', { opening: 'later', items: [item({ kind: 'test', test_id: 't' })] })] },
  { classroom_id: 'b', next_opening_at: null, units: [unit('open', { items: [item({ kind: 'test', test_id: 't' })] })] },
];
same(isWaiting(plans, ['a'], { testId: 't' }), true, 'in a unit without a date');
same(isWaiting(plans, ['a', 'b'], { testId: 't' }), false, 'but not when another class has it open');
same(isWaiting(plans, ['a'], { unitId: 'later' }), true, 'or about to go there');
same([isWaiting(plans, ['a'], {}), isWaiting(plans, [], { testId: 't' }), isWaiting(plans, ['c'], { testId: 't' })], [false, false, false], 'not outside any unit');

console.log('--- how far a unit is ---');
same(partsDone(unit('Notes', { items: [item({})] })), null, 'notes are not something to finish');
same(
  partsDone(unit('Week 1', { items: [item({ done: 2, total: 2 }), item({ done: 1, total: 2 }), item({}), item({ done: 1, total: 1 })] })),
  { done: 2, total: 3 },
  'what is only begun is not done',
);

console.log('--- copying a class ---');
same(['2028-02-29', '2027-02-29', '2027-2-1', 'soon', ''].map(isDay), [true, false, false, false, false], 'days of the calendar');
const ahead = (days: number) => new Date(Date.UTC(2030, 0, 1 + days, 12)).toISOString();
const planUnit = (id: string, opens_at: string | null, opening: 'now' | 'at' | 'later' = opens_at ? 'at' : 'later') => ({
  id, title: id, old_opens_at: null, opening, opens_at,
});
const planWork = (id: string, unit_id: string | null, fields: Partial<CopyPlan['work'][number]> = {}) => ({
  kind: 'test' as const, id, title: id, unit_id, old_available_from: null, old_due_at: null,
  available_from: null, due_at: null, needs_deadline: false, ...fields,
});
const copyPlan: CopyPlan = {
  units: [planUnit('open', null, 'now'), planUnit('one', ahead(1)), planUnit('two', ahead(8))],
  work: [planWork('t', 'one', { due_at: ahead(3), needs_deadline: true }), planWork('loose', null, { needs_deadline: true, due_at: ahead(4) })],
};
const typedDates = datesOf(copyPlan);
const now = Date.UTC(2029, 11, 1);
const look = (changes: typeof typedDates, looseWait = false) => dateIssues(copyPlan, { ...typedDates, ...changes }, { looseWait, now });
same(look({}), {}, 'nothing odd about it');
same(copyToSave(copyPlan, typedDates).units.map((one) => [one.opening, one.opens_at]), [['now', null], ['at', ahead(1)], ['at', ahead(8)]], 'the dates go back as they came');
same(copyToSave(copyPlan, { ...typedDates, one: { from: '', due: '' } }).units[1], { id: 'one', opening: 'later', opens_at: null }, 'a cleared date waits for another');
same(look({ one: { from: inputWhen(ahead(8)), due: '' } }), { one: 'sameDay', two: 'sameDay' }, 'two units on one day');
same(look({ one: { from: '2020-01-01 09:00', due: '' }, two: { from: 'soon', due: '' } }), { one: 'past', two: 'bad' }, 'in the past, and not a date');
same(look({ t: { from: '', due: '' } }), { t: 'deadline' }, 'a deadline that is needed');
same(look({ t: { from: '', due: '' }, one: { from: '', due: '' } }), {}, 'but not while its unit waits');
same([look({ loose: { from: '', due: '' } }), look({ loose: { from: '', due: '' } }, true)], [{ loose: 'deadline' }, {}], 'nor outside one, when that waits too');
same(look({ t: { from: inputWhen(ahead(5)), due: inputWhen(ahead(3)) } }), { t: 'order' }, 'closing before it opens');

console.log('--- keeping and handing in ---');
const local = memoryStore('check');
const at = (minute: number) => new Date(Date.UTC(2026, 0, 1, 0, minute)).toISOString();
await local.addOutbox({ op_id: 'work', kind: 'practice.finished', created_at: at(0) });
await store(local, 'progress:all', { days: 7 }, at(1), 'first');
await store(local, 'focus', { classroom_id: 'a' }, at(2), 'focus');
await store(local, 'progress:all', { days: 90 }, at(3), 'second');
same((await local.listOutbox()).map((op) => op.op_id), ['work', 'focus', 'second'], 'only the last choice of a key waits');
await takePulled(local, [
  { key: 'progress:all', value: { days: 30 }, changed_at: at(2) },
  { key: 'practice:all', value: { mode: 'm' }, changed_at: at(2) },
]);
same((await readStored(local, 'progress:all'))?.value, { days: 90 }, 'a pull leaves a choice still waiting alone');
same((await readStored(local, 'practice:all'))?.value, { mode: 'm' }, 'and brings the others');
await local.removeOutbox(['second']);
await takePulled(local, [{ key: 'progress:all', value: { days: 30 }, changed_at: at(2) }]);
same((await readStored(local, 'progress:all'))?.value, { days: 30 }, 'once handed in, the server is right, whatever the clocks say');
const guest = memoryStore('guest');
await store(guest, 'practice:all', { mode: 'm' }, at(1), null);
same([(await readStored(guest, 'practice:all'))?.value, await guest.listOutbox()], [{ mode: 'm' }, []], 'a guest keeps it, with nothing to hand in');

console.log('--- syncs take turns ---');
const begun: SyncRequest[] = [];
const finish: ((failed?: boolean) => void)[] = [];
const sync = syncTurns((request) => {
  begun.push(request);
  return new Promise<number>((resolve, reject) => {
    const nth = begun.length;
    finish.push((failed) => (failed ? reject(new Error('offline')) : resolve(nth)));
  });
});
const ask = (pull: boolean, userId = 'u') => sync({ pull, userId });
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const full = ask(true);
const changes = [ask(false), ask(true)];
await settle();
same(begun.length, 1, 'one at a time');
finish[0]();
same(await full, 1, 'the first is its own');
await settle();
same(begun.map((request) => request.pull), [true, false], 'a change made meanwhile is handed in right after, without fetching twice');
finish[1]();
same(await Promise.all(changes), [2, 2], 'by one sync for all of them');
const failing = ask(true).catch(() => 'failed');
const [ofOld, ofNew] = [ask(false), ask(true, 'somebody else')];
finish[2](true);
same(await failing, 'failed', 'one that fails');
await settle();
same(
  begun.slice(3).map((request) => [request.userId, request.pull]),
  [['somebody else', true]],
  'does not stop the next, which is for whoever is signed in by then',
);
finish[3]();
await Promise.all([ofOld, ofNew]);

console.log('--- the Practise page’s choice ---');
let many: PracticeChoice = {};
for (let n = 0; n < 45; n += 1) many = withDeckChoice(many, `d${n}`, { lessons: ['1'] }, n);
check(Object.keys(many.decks!).length === 40 && !many.decks!.d4 && Boolean(many.decks!.d44), 'the 40 decks used last are kept');
const once = withDeckChoice({ decks: { d: { lessons: ['1'], at: 1 } } }, 'd', { tags: ['n5'] }, 2);
same(once.decks!.d, { lessons: ['1'], at: 2, tags: ['n5'] }, 'changing the tags keeps the lessons');
same(
  legacyPracticeChoice(JSON.stringify({
    mode: 'tango_to_imi', deckId: 'kb-x', source: 'all', requireKanji: true,
    decks: { 'kb-x': { lessons: ['1', 2], tags: [], at: 5 }, other: { at: 9 }, broken: null },
  })),
  {
    value: {
      mode: 'tango_to_imi', deck_id: 'kb-x', source: 'all', options: { require_kanji: true },
      decks: { other: { at: 9 }, 'kb-x': { lessons: ['1'], tags: [], at: 5 }, broken: { at: 0 } },
    },
    at: 9,
  },
  'one saved by an earlier version is taken over, dated when it last changed',
);
same(legacyPracticeChoice('{'), null, 'a damaged one is not');

console.log(failures === 0 ? '\nfocus check: PASS' : `\nfocus check: ${failures} FAILED`);
process.exit(failures === 0 ? 0 : 1);
