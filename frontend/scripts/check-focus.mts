/**
 * Checks what studying for a class means on the device, and how a remembered
 * choice is kept and handed in.
 *
 *   npm run check:focus        # no server needed
 */

import { classDecks, focusedClass, pickedLessons, startingDeck, studyOf } from '../src/lib/focus.ts';
import { legacyPracticeChoice, withDeckChoice, type PracticeChoice } from '../src/lib/preferences.ts';
import { draftOf, lessonsGone, moved, studiesToSave } from '../src/lib/studies.ts';
import { readStored, store, takePulled } from '../src/offline/preferenceStore.ts';
import { syncTurns, type SyncRequest } from '../src/offline/syncTurns.ts';
import { memoryStore } from '../src/offline/store/memory.ts';
import type { Classroom, DeckMeta } from '../src/types/index.ts';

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
same(focusedClass([a], null)?.id, 'a', 'never chosen: the only class');
same(focusedClass([a, old], null)?.id, 'a', 'an archived class does not count');
same(focusedClass([a, b], null), null, 'never chosen, two classes: all my study');
same(focusedClass([], null), null, 'no class: all my study');
same(focusedClass([a], { classroom_id: null }), null, 'all my study, chosen on purpose, beats the only class');
same(focusedClass([a, b], { classroom_id: 'b' })?.id, 'b', 'the chosen class');
same(focusedClass([a, old], { classroom_id: 'old' })?.id, 'old', 'an archived class can still be chosen');
same(focusedClass([a], { classroom_id: 'left' })?.id, 'a', 'a class since left: as if never chosen');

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

console.log('--- editing what a class studies ---');
const draft = draftOf([study('a', ['1', '9']), study('b'), study('c', ['9'])]);
same(draft.map((item) => item.lesson_keys), [['1', '9'], [], ['9']], 'the whole deck is edited as no lesson chosen');
same(moved(draft, 1, -1).map((item) => item.deck_id), ['b', 'a', 'c'], 'one moves up');
same(moved(draft, 2, 1).map((item) => item.deck_id), ['a', 'b', 'c'], 'the last cannot move down');
same(draft.map((item) => lessonsGone(item, known)), [false, false, true], 'lessons all gone are not the whole deck');
check(!lessonsGone(draft[2], null), 'and are not judged before the deck is read');
same(
  studiesToSave(draft.slice(0, 2), { a: known }),
  [{ deck_id: 'a', lesson_keys: ['1'] }, { deck_id: 'b', lesson_keys: null }],
  'a lesson the deck lost is not sent, and the whole deck is sent as null',
);
same(studiesToSave(draft.slice(0, 1), {})[0].lesson_keys, ['1', '9'], 'an unread deck keeps what it had');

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
const ask = (pull: boolean, userId = 'u') => sync({ pull, userId, isStudent: true });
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
