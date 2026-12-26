/**
 * Checks what studying for a class means on the device, and how a remembered
 * choice is kept and handed in.
 *
 *   npm run check:focus        # no server needed
 */

import { classDecks, focusedClass, pickedCharacters, pickedLessons, startingDeck, studyOf } from '../src/lib/focus.ts';
import { legacyPracticeChoice, withDeckChoice, type PracticeChoice } from '../src/lib/preferences.ts';
import { between, characterAt, parseCharacters, spanOf } from '../src/lib/characters.ts';
import {
  earlier, isDone, isWaiting, lessonsGone, moved, nextUnit, partsDone, stepDraft, stepInput, stepProblem, unitDraft, unitProblem, upgraded, withMarks,
} from '../src/lib/curriculum.ts';
import { sizeOf } from '../src/lib/files.ts';
import { homeworkDone, upgradedHomework, withHomeworkMarks } from '../src/lib/homework.ts';
import { blankQuestion, isUnfinished, releaseProblem } from '../src/lib/questions.ts';
import { newPart, partDraft, partInput } from '../src/lib/workParts.ts';
import { getKind } from '../src/steps/registry.ts';
import { copyToSave, dateIssues, datesOf, type CopyPlan } from '../src/lib/copyClass.ts';
import { inputWhen, isDay } from '../src/lib/when.ts';
import { readFavourites, starredItems, storeFavourite, takeFavourites } from '../src/offline/favouriteStore.ts';
import { choiceOf, DEFAULT_FILTER, filterOf, isNarrowed, problemItems } from '../src/lib/statsFilter.ts';
import { readStored, store, takePulled } from '../src/offline/preferenceStore.ts';
import { syncTurns, type SyncRequest } from '../src/offline/syncTurns.ts';
import { memoryStore } from '../src/offline/store/memory.ts';
import type { Assignment, ClassUnit, Classroom, DeckMeta, Step, WorkPart } from '../src/types/index.ts';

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

console.log('--- favourites ---');
{
  const at = (minute: number) => new Date(Date.UTC(2026, 0, 1, 8, minute)).toISOString();
  const star = (item: string, minute: number, starred = true) => ({ item, starred, changed_at: at(minute) });
  const local = memoryStore('u');
  await storeFavourite(local, star('kanji:学', 1), 'one');
  await storeFavourite(local, star('word:x', 2), 'two');
  same(starredItems(await readFavourites(local)), ['word:x', 'kanji:学'], 'the latest first');
  await storeFavourite(local, star('kanji:学', 3, false), 'three');
  same((await local.listOutbox()).map((op) => op.op_id), ['two', 'three'], 'only the last change of an item is handed in');
  await takeFavourites(local, [star('kanji:学', 0), star('word:y', 0), star('word:z', 0, false)]);
  same(starredItems(await readFavourites(local)), ['word:x', 'word:y'], 'what waits here beats the server, which is right about the rest');
  await local.removeOutbox(['two', 'three']);
  await takeFavourites(local, [star('word:y', 0)]);
  same(starredItems(await readFavourites(local)), ['word:y'], 'one the server refused goes');
  const guest = memoryStore('guest');
  await storeFavourite(guest, star('kanji:学', 1), null);
  same([starredItems(await readFavourites(guest)), await guest.listOutbox()], [['kanji:学'], []], 'a guest\'s stay on the device');
}

console.log('--- what My progress is narrowed to ---');
{
  const chosen = { ...DEFAULT_FILTER, days: 7, deckId: 'd', lesson: 'L1', tags: ['jlpt:N5'], kind: 'dakuten' };
  same(filterOf(choiceOf(chosen), [7, 30]), chosen, 'filters are remembered as they were');
  same(filterOf({ days: 7, deck_id: 'd' }, [7, 30]), { ...DEFAULT_FILTER, days: 7, deckId: 'd' }, 'a choice of an older version is still read');
  same(filterOf({ days: 8 }, [7, 30]).days, 30, 'a period no longer offered is the usual one');
  check(!isNarrowed({ deckId: 'd', kind: 'dakuten' }) && isNarrowed({ mode: 'x' }) && isNarrowed({ tags: ['x'] }), 'a deck and a kind of mistake need no server');
  const word = (name: string, answers: number, accuracy: number, mistakes = {}) =>
    ({ key: name, item: `word:${name}`, word: name, answers, accuracy, mistakes });
  const kanji = (name: string, status: string, mistakes = {}) => ({ kanji: name, status, mistakes });
  const report = {
    thresholds: { min_answers: 5, strong: 0.9 },
    words: [word('a', 9, 0.2, { dakuten: 1 }), word('b', 2, 0, { dakuten: 2 }), word('c', 9, 1)],
    kanji: [kanji('学', 'weak'), kanji('生', 'strong', { dakuten: 1 })],
  } as unknown as Parameters<typeof problemItems>[0];
  same(problemItems(report, null), ['word:a', 'kanji:学'], 'practise these: words judged and not strong, then weak kanji');
  same(problemItems(report, 'dakuten'), ['word:b', 'word:a', 'kanji:生'], 'or whatever one kind of mistake was made on, the most often first');
  same(problemItems({ ...report, words: report.words.map((one) => ({ ...one, item: undefined })) }, null), ['kanji:学'], 'a copy saved by an older version names no words');
}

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
{
  const mine = [...decks, { ...deck('mine'), is_owner: true }, { ...deck('other'), is_owner: true }, { ...deck('theirs'), is_owner: false }];
  const under = (...deck_ids: string[]) => classDecks(mine, studying, { deck_ids }).map((d) => d.id);
  same(under('mine'), ['two', 'one', 'shared', 'mine'], 'then an own one listed under it');
  same(under('theirs', 'gone'), ['two', 'one', 'shared'], 'but none of somebody else, or gone');
  same(under('one'), ['two', 'one', 'shared'], 'nor one the class has anyway');
}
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

const byKanji = (characters: string[], keys: string[] | null = null) => ({ ...study('d', keys), characters });
const lessonsOf = [{ key: '1', name: '1', kanji: ['山', '川'] }, { key: '2', name: '2', kanji: ['空'] }];
same(pickedCharacters(byKanji(['空']), null, lessonsOf), ['空'], 'covered by kanji: those');
same(pickedCharacters(byKanji(['花'], ['1']), null, lessonsOf), ['山', '川', '花'], 'and those of the lessons besides');
same(pickedLessons(byKanji(['花'], ['1']), null, known), { lessons: [], gone: false }, 'then no lesson is singled out');
const mine = { lessons: ['2'], class_lessons: ['花'], at: 1 };
same(pickedCharacters(byKanji(['花']), mine, lessonsOf), [], 'their own lessons instead');
same(pickedLessons(byKanji(['花']), mine, known).lessons, ['2'], 'stay picked');
same(pickedCharacters(byKanji(['空']), mine, lessonsOf), ['空'], 'until the class goes on to other kanji');

console.log('--- choosing kanji ---');
const order = [...'一二三四五六七八九十'];
const typed = (text: string) => parseCharacters(text, order);
same(typed('1-3').characters.join(''), '一二三', 'by their numbers');
same(typed('四 – 六, 10').characters.join(''), '四五六十', 'from one to another, and one more');
same(typed('九一').characters.join(''), '一九', 'typed, put in order');
same(typed('山 2 99 5-2'), { characters: ['二'], unknown: ['山', '99', '5-2'] }, 'and what is not among them');
same([characterAt('10', order), characterAt('三', order), characterAt('11', order), characterAt('x', order)], ['十', '三', null, null], 'one end of a range');
same(between(order, null, '三').join(''), '一二三', 'an end left out is the first or the last');
same([between(order, '三', '一'), between(order, '山', null)], [[], []], 'nothing backwards, nor from what is not there');
same([spanOf([...'三一二']), spanOf([...'六五四三二一'], order), spanOf([...'一二三四五七'], order)], ['三一二', '一 – 六 (6)', '一二三四五 +1'], 'as one short line');

console.log('--- editing the plan ---');
const item = (fields: Partial<Step>): Step => ({
  id: 'i', kind: 'note', title: '', settings: {}, is_open: true, opens_at: null, deck_id: null, deck_title: '',
  available: true, assignment_id: null, test_id: null, due_at: null, ...fields,
});
const unit = (id: string, fields: Partial<ClassUnit> = {}): ClassUnit => ({
  id, title: id, opening: 'now', opens_at: null, is_open: true, is_current: false, items: [], ...fields,
});
const sent = (step: Step) => stepInput(getKind(step.kind)!, stepDraft(step));
const wrong = (step: Step) => stepProblem(getKind(step.kind)!, stepDraft(step));
const always = { opens_at: null, after: [] };
same(moved(['a', 'b', 'c'], 1, -1), ['b', 'a', 'c'], 'one moves up');
same(moved(['a', 'b', 'c'], 2, 1), ['a', 'b', 'c'], 'the last cannot move down');
same(
  sent(item({ kind: 'exercise', deck_id: 'a', settings: { characters: ['山'], lesson_keys: [], labels: null, mode: 'tango_to_imi', options: {} } })),
  { title: '', deck_id: 'a', settings: { characters: ['山'], mode: 'tango_to_imi' }, kind: 'exercise', ...always },
  'an exercise is sent with only what was chosen',
);
same(
  sent(item({ title: ' Book ', settings: { url: 'example.org/24' } })),
  { title: 'Book', settings: { url: 'https://example.org/24' }, kind: 'note', ...always },
  'a link gets its https',
);
same(sent(item({ kind: 'homework', assignment_id: 'h', title: 'Reading' })), { assignment_id: 'h', kind: 'homework', ...always }, 'homework by what it refers to');
same(
  sent(item({ title: 'x', after: [{ unit_id: null, step_id: 's', handed_in: true, title: 'S', kind: 'homework', met: null }] })).after,
  [{ unit_id: null, step_id: 's', handed_in: true }],
  'with what it waits for',
);
same(
  [wrong(item({})), wrong(item({ settings: { url: 'javascript:alert(1)' } })), wrong(item({ kind: 'exercise' })), wrong(item({ kind: 'test' })), wrong(item({ title: 'x' }))],
  ['curriculum.needNote', 'curriculum.badLink', 'steps.needDeck', 'steps.needWork', null],
  'what is missing is said',
);
same([lessonsGone(['9'], known), lessonsGone([], known), lessonsGone(['9'], null)], [true, false, false], 'lessons all gone are not the whole deck, and not judged before the deck is read');
const unitWrong = (fields: Partial<ReturnType<typeof unitDraft>>) => unitProblem({ ...unitDraft(unit('Week 1')), ...fields });
same(
  [unitWrong({}), unitWrong({ title: ' ' }), unitWrong({ opening: 'at' }), unitWrong({ opening: 'at', opens_at: 'soon' })],
  [null, 'curriculum.needTitle', 'curriculum.needDate', 'curriculum.needDate'],
  'a unit needs a title, and a date when it opens at one',
);
const three = [unit('a', { items: [item({ id: 'a1' })] }), unit('b', { items: [item({ id: 'b1' }), item({ id: 'b2' })] }), unit('c')];
const ids = (units: ClassUnit[]) => units.map((one) => [one.id, ...one.items.map((step) => step.id)].join(' '));
same(ids(earlier(three, 'b')), ['a a1'], 'a unit waits for those before it');
same(ids(earlier(three, 'b', 'b2')), ['a a1', 'b b1'], 'a step also for those before it in its unit');
same([ids(earlier(three, null)).length, ids(earlier(three, 'b', null))[1]], [3, 'b b1 b2'], 'and a new one for all there is');

same(
  [wrong(item({ kind: 'reading' })), wrong(item({ kind: 'file' })), sent(item({ kind: 'reading', settings: { text: ' 山 ', mark: false } })).settings],
  ['steps.needText', 'steps.needFile', { text: '山' }],
  'a reading needs its text, a handout its file',
);
const asked = item({ kind: 'note', settings: { mark: true } });
same([getKind('note')!.finishable(asked), getKind('note')!.finishable(item({}))], [true, false], 'a note is waited for only when it is marked');
const marks = [{ kind: 'step.marked', step_id: 'i', done: false }, { kind: 'garden.clear' }, { kind: 'step.marked', step_id: 'i', done: true }];
const plan = { classroom_id: 'a', next_opening_at: null, units: [unit('u', { items: [{ ...asked, done: 0, total: 1 }, item({ id: 'j' })] })] };
same(withMarks(plan, marks).units[0].items.map(isDone), [true, false], 'marked on the device, it shows before the server knows');
same([sizeOf(300), sizeOf(340_000), sizeOf(1_500_000), sizeOf(500 * 1024 * 1024)], ['1 kB', '332 kB', '1.4 MB', '500 MB'], 'how large a file is');

console.log('--- the next unit ---');
const following = room('f', { ordering: { deck_id: 'd', title: 'D' } });
const day = (n: number) => new Date(Date.UTC(2030, 0, n)).toISOString();
const planned = (id: string, n: number) =>
  unit(id, {
    opening: 'at', opens_at: day(n), characters: ['一', '二', '三'],
    items: [item({ kind: 'exercise', deck_id: 'd', settings: { characters: ['一'], mode: 'tango_to_reading', readable_to: '三' } })],
  });
const next = nextUnit(following, [planned('a', 1), planned('b', 4)], ['四', '五'])!;
same(
  [next.pace, next.size, next.first_at, next.exercises, next.readable, next.characters, next.limit],
  ['characters', 3, day(7), ['tango_to_reading'], true, ['四', '五'], 1],
  'as many kanji, as far apart and with the same exercises as the last',
);
same(nextUnit(following, [], ['四'])!.opening, 'later', 'without a date where there are none');
same([nextUnit(following, [], []), nextUnit(room('x'), [], ['四'])], [null, null], 'none with nothing left, or no ordering');

console.log('--- a plan kept by an older version ---');
const old1 = { id: 'o', kind: 'lessons', title: 'Course', deck_id: 'd', lesson_keys: ['1'], available: true, text: '', url: null };
const [read] = upgraded({ classroom_id: 'a', next_opening_at: null, units: [unit('u', { items: [old1 as unknown as Step] })] }).units[0].items;
same([read.kind, read.title, read.deck_title, read.settings.lesson_keys, read.is_open], ['exercise', '', 'Course', ['1'], true], 'its lessons are an exercise');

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
same(begun.map((request) => request.pull), [true, 'ifChanged'], 'a change made meanwhile is handed in right after, and fetched again only if there was one');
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

console.log('--- parts of homework and tests ---');
const about = { deck_id: 'd', settings: { characters: ['山'], readable_to: '山' } };
const kindOf = (key: string) => getKind(key)!;
same(newPart(kindOf('exercise'), 'homework', about).settings, { mode: 'tango_to_imi', ...about.settings }, 'an exercise in homework starts from the unit');
const drawn = newPart(kindOf('exercise'), 'test', about);
same([drawn.kind, drawn.settings.drawn_from], ['questions', { deck_id: 'd', mode: 'tango_to_imi', ...about.settings }], 'in a test it becomes questions to draw');
same(kindOf('questions').start!('unit', about).kind, 'homework', 'questions in a unit come as homework');
same(kindOf('questions').problem(drawn), 'steps.needQuestions', 'questions are needed');
const answered = { ...blankQuestion('text'), prompt: '山', expected_text: 'やま' };
same(
  [answered, blankQuestion('text'), { ...answered, expected_text: ' ' }, blankQuestion('choice')].map(isUnfinished),
  [false, true, true, true], 'a question needs its text and its answer',
);
same(kindOf('questions').problem({ ...drawn, questions: [answered] }), null, 'a finished one can be saved');
same(
  [releaseProblem('on_close', null, false), releaseProblem('after_last_attempt', null, true), releaseProblem('on_close', null, true)],
  ['tests.resultsNeedDeadline', 'tests.resultsNeedLimit', null], 'answers that would never come out are told',
);
const savedPart = {
  ...item({ id: 'p', kind: 'questions', title: 'Q' }), settings: { max_attempts: 2 },
  questions: [{
    id: 'q', position: 0, answer_type: 'text', prompt: '山', prompt_note: '', points: 1, options: [], expected_text: 'やま',
    kana_answer: null, accepted_answers: [],
  }],
} as unknown as WorkPart;
same(partInput(partDraft(savedPart)).id, 'p', 'a saved part goes back as itself');
check(!('id' in partInput(partDraft(savedPart, true))), 'a copy of it as a new one');
const newer = partInput({ ...partDraft(savedPart), kind: 'newer' });
same([newer.kind, newer.settings], ['newer', { max_attempts: 2 }], 'one this app does not know goes back as it came');

const kept = { id: 'h', deck_id: 'd', deck_title: 'D', mode: 'tango_to_reading', lesson_keys: ['1'], my_submission: { passed: true } };
const [older] = [kept as unknown as Assignment].map(upgradedHomework);
same(
  [older.parts.length, older.parts[0].kind, older.parts[0].settings.lesson_keys, older.parts[0].id, homeworkDone(older)],
  [1, 'exercise', ['1'], '', { done: 1, total: 1 }], 'homework an older version kept has one part',
);
const marking = { ...older, parts: [{ ...older.parts[0], id: 'a', done: 0 }, { ...older.parts[0], id: 'b', done: 0, is_open: false, total: null }] };
same(
  homeworkDone(withHomeworkMarks([marking], [{ kind: 'step.marked', step_id: 'a', done: true }])[0]),
  { done: 1, total: 2 }, 'what was marked offline counts, and what is locked is still to do',
);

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
