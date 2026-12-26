import { expect, test, type Locator, type Page } from '@playwright/test';

import { World, openAs } from './world';

const button = (page: Page | Locator, name: string | RegExp) => page.getByRole('button', { name, exact: typeof name === 'string' });
const pick = (page: Page, name: string) => page.getByRole('checkbox', { name: `Select ${name}`, exact: true });
/** The words shown, in their order. */
const words = (page: Page) =>
  page.getByRole('button', { name: /^Open / }).evaluateAll((all) => all.map((one) => one.getAttribute('aria-label')!.replace('Open ', '')));

/** What the deck holds on the server: each word with its lesson's name and its tags. */
async function saved(world: World, student: Awaited<ReturnType<World['account']>>, deckId: string) {
  const deck = await world.deckDetail(student, deckId);
  const names = new Map((deck.lessons ?? []).map((lesson) => [lesson.key, lesson.name]));
  return Object.fromEntries(
    deck.entries.flatMap((entry) => entry.vocab.map((word) => [word.surface, `${names.get(entry.lesson ?? word.lesson ?? '') ?? ''}|${(word.labels ?? []).join()}|${word.imi}`])),
  );
}

test('a deck is rows that are sorted, opened one by one, and changed together', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  const deck = await world.deck(student, 'Mine', true);
  const before = await saved(world, student, deck.id);
  const all = Object.keys(before);
  await openAs(page, student, '#/myDecks');
  await page.getByRole('link', { name: 'Open Mine', exact: true }).click();
  await expect.poll(() => words(page)).toEqual(all);
  await button(page, 'Sort by: Lesson').click();
  await button(page, 'Sort by: Lesson').click();
  await expect.poll(async () => (await words(page))[0]).toBe(all.find((word) => before[word].startsWith('Lesson 5')));
  await page.getByLabel('Search words, meanings, tags').fill(all[1]);
  await expect.poll(() => words(page)).toContain(all[1]);
  await page.getByLabel('Search words, meanings, tags').fill('');
  await button(page, 'Sort by: Word').click();

  // One at a time, on to the next without closing.
  const order = await words(page);
  await button(page, `Open ${order[0]}`).click();
  await page.getByLabel('Meaning of word 1', { exact: true }).fill('changed here');
  await button(page, 'Next').click();
  await expect(page.getByText(`2 of ${all.length}`, { exact: true })).toBeVisible();
  await page.getByLabel('Meaning of word 1', { exact: true }).fill('and here');
  await button(page, 'Done').click();

  await pick(page, order[2]).click();
  await pick(page, order[3]).click();
  await expect(page.getByText('Selected: 2', { exact: true })).toBeVisible();
  await button(page, 'Tags…').click();
  await page.getByRole('dialog').getByRole('textbox').first().fill('evening');
  await page.keyboard.press('Enter');
  await button(page, 'Change 2 words').click();
  await pick(page, order[4]).click();
  await button(page, 'Delete').click();
  await expect.poll(() => words(page)).not.toContain(order[4]);

  // Nothing of it is in the deck until it is saved.
  expect(await saved(world, student, deck.id)).toEqual(before);
  await button(page, 'Save changes').click();
  await expect(page.getByText(/^Saved/)).toBeVisible();
  const after = await saved(world, student, deck.id);
  expect(Object.keys(after).sort()).toEqual(all.filter((word) => word !== order[4]).sort());
  expect([after[order[0]].split('|')[2], after[order[1]].split('|')[2]]).toEqual(['changed here', 'and here']);
  expect([after[order[2]].split('|')[1], after[order[3]].split('|')[1]]).toEqual(['evening', 'evening']);
});

test('words move to a new deck, and decks become one', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'First 2', true);
  await world.deck(student, 'First 10', true);
  await openAs(page, student, '#/myDecks');
  await page.getByRole('link', { name: 'Open First 2', exact: true }).click();
  await expect.poll(async () => (await words(page)).length).toBeGreaterThan(3);
  const [one, two, ...rest] = await words(page);
  await pick(page, one).click();
  await pick(page, two).click();
  await button(page, 'Move or copy…').click();
  await page.getByLabel('Deck name').last().fill('Taken out');
  await button(page.getByRole('dialog'), 'Move').click();
  await expect(page.getByText('Words moved: 2.')).toBeVisible();
  await expect.poll(async () => (await words(page)).sort()).toEqual([...rest].sort());

  await button(page, 'All decks').click();
  await expect(page.getByRole('link', { name: 'Open Taken out', exact: true })).toBeVisible();
  await button(page, 'Select decks').click();
  await page.getByRole('checkbox', { name: 'First 2', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Taken out', exact: true }).click();
  await button(page, 'Merge…').click();
  await page.getByLabel('Name of the merged deck').fill('Together');
  await button(page, 'Merge').click();
  await expect(page.getByText('Merged into Together.')).toBeVisible();
  const mine = (await world.decks(student)).filter((deck) => deck.is_owner);
  expect(mine.map((deck) => deck.title).sort()).toEqual(['First 10', 'Together']);
  const [into] = mine.filter((deck) => deck.title === 'Together');
  expect(Object.keys(await saved(world, student, into.id)).sort()).toEqual([one, two, ...rest].sort());
});

test('a shared deck is looked at, not changed', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const room = await world.room(teacher, 'The class', [student]);
  const deck = await world.deck(teacher, 'From the teacher', true);
  await world.studies(teacher, room, deck.id, null);
  await openAs(page, student, '#/myDecks');
  await page.getByRole('tab', { name: 'Shared decks', exact: true }).click();
  await page.getByRole('link', { name: 'Open From the teacher', exact: true }).click();
  await expect.poll(async () => (await words(page)).length).toBeGreaterThan(3);
  const [first] = await words(page);
  await button(page, `Open ${first}`).click();
  await expect(page.getByRole('dialog').getByText('Not practised')).toBeVisible();
  await button(page, 'Done').click();
  await expect(button(page, 'Add a word')).toHaveCount(0);
  await pick(page, first).click();
  await expect(button(page, 'Delete')).toHaveCount(0);
  await button(page, 'Practise').last().click();
  await expect(page).toHaveURL(/#\/review/);
});
