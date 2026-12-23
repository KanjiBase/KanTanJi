import { expect, test, type Page } from '@playwright/test';

import { World, enter, openAs, openCustom } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

async function rate(page: Page, answer: string): Promise<void> {
  await button(page, 'Show the answer').click();
  await button(page, answer).click();
}

/** A student in a class that studies the whole deck of ten words. */
async function learner(page: Page, world: World) {
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, deck.keys);
  return { student, deck };
}

test('a set ends, says so without a mark, and more is only offered', async ({ page, request }) => {
  const world = new World(request);
  const { student } = await learner(page, world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');

  await button(page, 'Start').click();
  await expect(page.getByText('1 of 5', { exact: true })).toBeVisible();
  for (const answer of ['Not yet', 'Almost', 'Got it', 'Not yet', 'Not yet']) await rate(page, answer);

  await expect(page.getByText('Done for today', { exact: true })).toBeVisible();
  await expect(page.getByText(/Today counts towards your streak/)).toBeVisible();
  await expect(page.locator('body')).not.toContainText('%');
  await expect.poll(async () => (await world.schedule(student)).states.length).toBe(5);

  await button(page, 'A few more').click();
  await expect(page.getByText('1 of 5', { exact: true })).toBeVisible();
  await expect(button(page, 'Show the answer')).toBeVisible();
});

test('stopping, or just leaving, keeps what was rated', async ({ page, request }) => {
  const world = new World(request);
  const { student } = await learner(page, world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');

  await button(page, 'Start').click();
  await rate(page, 'Got it');
  await rate(page, 'Not yet');
  await button(page, 'Stop here').click();
  await expect(page.getByText('Done for today', { exact: true })).toBeVisible();
  await page.reload();
  await page.goto('/#/decks');
  await expect(page.getByText('Done for today.', { exact: true })).toBeVisible();
  await expect.poll(async () => (await world.schedule(student)).states.length).toBe(2);

  await button(page, 'A few more').click();
  await rate(page, 'Got it');
  await expect(page.getByText('2 of 5', { exact: true })).toBeVisible();
  await page.goto('/#/home');
  await expect.poll(async () => (await world.schedule(student)).states.length).toBe(3);
});

test('coming back after months shows no pile, only a small set', async ({ page, request }) => {
  const world = new World(request);
  const { student, deck } = await learner(page, world);
  await world.cards(student, deck.id, 10, 90);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');

  for (const hash of ['#/decks', '#/home']) {
    await page.goto(`/${hash}`);
    const today = page.getByTestId('today');
    await expect(today.getByRole('button', { name: 'Start' })).toBeVisible();
    await expect(today).toHaveText(/^TodayA small set of flash cards, about 3 min\.Start51020$/);
  }
  await page.goto('/#/decks');
  await expect(button(page, 'Custom practice…')).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/\bdue\b|overdue|behind|missed|waiting/i);
  await page.getByTestId('today').getByRole('radio', { name: '5', exact: true }).click();
  await button(page, 'Start').click();
  await expect(page.getByText('1 of 5', { exact: true })).toBeVisible();
});

test('the keyboard turns a card over and answers', async ({ page, request }) => {
  const world = new World(request);
  const { student } = await learner(page, world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  await button(page, 'Start').click();
  await expect(page.getByText('1 of 5', { exact: true })).toBeVisible();
  await page.keyboard.press('2');
  await expect(page.getByText('1 of 5', { exact: true })).toBeVisible();
  for (const [key, position] of [['1', 2], ['2', 3], ['3', 4]] as const) {
    await page.keyboard.press('Space');
    await expect(button(page, 'Got it')).toBeVisible();
    await page.keyboard.press(key);
    await expect(page.getByText(`${position} of 5`, { exact: true })).toBeVisible();
  }
});

test('a set done offline syncs later', async ({ page, request, context }) => {
  const world = new World(request);
  const { student } = await learner(page, world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  await expect(button(page, 'Start')).toBeVisible();
  await context.setOffline(true);
  await button(page, 'Start').click();
  for (let card = 0; card < 5; card += 1) await rate(page, 'Got it');
  await expect(page.getByText('Done for today', { exact: true })).toBeVisible();
  expect((await world.schedule(student)).states).toHaveLength(0);
  await context.setOffline(false);
  await expect.poll(async () => (await world.schedule(student)).states.length, { timeout: 60_000 }).toBe(5);
});

test('custom practice still starts an exercise, or cards of one kind', async ({ page, request }) => {
  const world = new World(request);
  const { student } = await learner(page, world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  await openCustom(page);
  await page.getByRole('radio', { name: /Pick the meaning/ }).click();
  await page.getByRole('button', { name: /^Start/ }).last().click();
  await expect(page).toHaveURL(/#\/quiz/);

  await page.goto('/#/decks');
  await openCustom(page);
  await page.getByRole('radio', { name: /Flash cards: recall/ }).click();
  await page.getByRole('button', { name: /^Start/ }).last().click();
  await expect(page).toHaveURL(/#\/review/);
  await expect(page.getByText('1 of 10', { exact: true })).toBeVisible();
  await expect(page.getByTestId('card-meaning')).toBeVisible();
});
