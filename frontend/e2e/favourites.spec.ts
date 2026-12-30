import { expect, test, type Page } from '@playwright/test';

import { World, enter, openAs } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

async function learner(world: World) {
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, deck.keys);
  return { student, deck };
}

const starred = async (world: World, student: Awaited<ReturnType<World['account']>>) =>
  (await world.favourites(student)).filter((one) => one.starred).length;

test('a starred word is practised from the Practise page, in any exercise', async ({ page, request }) => {
  const world = new World(request);
  const { student } = await learner(world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  const tile = page.getByTestId('favourites');
  await expect(tile.getByRole('button', { name: 'Start: Favourites' })).toBeDisabled();

  await button(page, 'Start').click();
  // The star would name the answer: it comes with it.
  await expect(page.getByRole('button', { name: /to favourites$/ })).toHaveCount(0);
  for (let card = 0; card < 2; card += 1) {
    await button(page, 'Show the answer').click();
    await page.getByRole('button', { name: /^Add .+ to favourites$/ }).click();
    await expect(page.getByRole('button', { name: /^Remove .+ from favourites$/ })).toBeVisible();
    await button(page, 'Got it').click();
  }
  await button(page, 'Stop here').click();
  await expect.poll(() => starred(world, student)).toBe(2);

  await page.goto('/#/decks');
  await page.reload();
  await button(page, 'See the list (2)').click();
  await expect(page.getByRole('button', { name: /^Remove .+ from favourites$/ })).toHaveCount(2);
  await page.getByRole('button', { name: /^Remove .+ from favourites$/ }).first().click();
  // It stays in the open list, to be put back.
  await expect(page.getByRole('button', { name: /^Add .+ to favourites$/ })).toHaveCount(1);
  await button(page, 'Close').first().click();
  await expect(button(page, 'See the list (1)')).toBeVisible();
  await expect.poll(() => starred(world, student)).toBe(1);

  await tile.getByRole('button', { name: /^Favourites: practise with/ }).click();
  await page.getByRole('radio', { name: /Pick the meaning/ }).click();
  await button(page, 'Done').click();
  await tile.getByRole('button', { name: 'Start: Favourites' }).click();
  await expect(page).toHaveURL(/#\/quiz/);
});

test('a star given offline reaches the account later', async ({ page, request, context }) => {
  const world = new World(request);
  const { student } = await learner(world);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  await expect(button(page, 'Start')).toBeVisible();
  await context.setOffline(true);
  await button(page, 'Start').click();
  await button(page, 'Show the answer').click();
  await page.getByRole('button', { name: /^Add .+ to favourites$/ }).click();
  expect(await starred(world, student)).toBe(0);
  await context.setOffline(false);
  await expect.poll(() => starred(world, student), { timeout: 60_000 }).toBe(1);
});
