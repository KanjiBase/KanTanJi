import { expect, test, type Page } from '@playwright/test';

import { World, enter, handedIn, openAs, tab } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

/** Choose an entry of a filter. */
async function choose(page: Page, filter: string, entry: string): Promise<void> {
  await button(page, filter).click();
  await page.getByRole('radio', { name: new RegExp(`^${entry}`) }).click();
}

/** A student who keeps misreading the first two words of a deck and reads the others. */
async function learner(world: World) {
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, deck.keys);
  await world.practise(student, deck.id, 10);
  await world.misread(student, deck.id, 2, 5);
  return { teacher, student, room, deck };
}

test('what goes wrong is practised from the page, in any exercise', async ({ page, request }) => {
  const world = new World(request);
  const { student } = await learner(world);
  await openAs(page, student, '#/stats');
  await enter(page, 'The class', '#/stats');

  const these = page.getByTestId('practise-these');
  // Two words; their weak kanji would only be asked through them again.
  await expect(button(page, 'Practise these 2')).toBeVisible();
  await expect(page.getByRole('button', { name: /^Add .+ to favourites$/ })).toHaveCount(2);
  await these.getByRole('button', { name: /^Problems: practise with/ }).click();
  await page.getByRole('radio', { name: /Type the reading/ }).click();
  await button(page, 'Done').click();
  await these.getByRole('button', { name: /^Practise these/ }).click();
  await expect(page).toHaveURL(/#\/quiz/);
  await expect(page.getByRole('textbox')).toBeVisible();
});

test('filters narrow the report, are remembered, and say when they need a connection', async ({ page, request, context }) => {
  const world = new World(request);
  const { student } = await learner(world);
  await openAs(page, student, '#/stats');
  await enter(page, 'The class', '#/stats');
  await tab(page, 'Activity').click();
  await expect(page.getByLabel(/^Answers: 20,/)).toBeVisible();

  await choose(page, 'Exercise', 'Pick the meaning');
  await expect(page.getByText('No answers match these filters.')).toBeVisible();
  await choose(page, 'Deck', 'Numbers');
  await choose(page, 'Lesson', 'Lesson 5');
  const saved = handedIn(page);
  await choose(page, 'Exercise', 'Type the reading');
  await expect(page.getByLabel(/^Answers: 2,/)).toBeVisible();
  await saved;
  await page.reload();
  await expect(button(page, 'Lesson')).toHaveText(/Lesson 5/);
  await tab(page, 'Activity').click();
  await expect(page.getByLabel(/^Answers: 2,/)).toBeVisible();

  await context.setOffline(true);
  await expect(page.getByText(/These filters need a connection/)).toBeVisible();
  // Nothing passes for the filtered view meanwhile.
  await expect(page.getByLabel(/^Answers:/)).toHaveCount(0);
  await button(page, 'Clear filters').click();
  await expect(page.getByLabel(/^Answers: 20,/)).toBeVisible();
});

test('what is known is the learner\'s to see, and a teacher sees no card marks', async ({ page, request, browser }) => {
  const world = new World(request);
  const { teacher, student, deck } = await learner(world);
  await world.cards(student, deck.id, 3, 0);
  await openAs(page, student, '#/stats');
  await enter(page, 'The class', '#/stats');
  await tab(page, 'What you know').click();
  await page.getByTestId('memory').getByRole('button').filter({ hasNotText: /^0/ }).first().click();
  await expect(page.getByTestId('schedule').getByRole('button', { name: /favourites$/ }).first()).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/\bdue\b|overdue|behind|waiting/i);
  await tab(page, 'Activity').click();
  await expect(page.getByTestId('cards-seen')).toContainText('Got it: 3');

  const other = await (await browser.newContext()).newPage();
  await openAs(other, teacher, '#/classes');
  await enter(other, 'The class');
  await tab(other, 'Progress').click();
  await expect(tab(other, 'Problems')).toBeVisible();
  await expect(tab(other, 'What you know')).toHaveCount(0);
  await expect(other.getByTestId('practise-these')).toHaveCount(0);
  await expect(other.getByRole('button', { name: /favourites$/ })).toHaveCount(0);
  await tab(other, 'Activity').click();
  await expect(other.getByTestId('cards-seen')).toContainText('3 cards looked at');
  await expect(other.getByTestId('cards-seen')).not.toContainText('Got it');
  await other.context().close();
});
