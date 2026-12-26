import { expect, test, type Page } from '@playwright/test';

import { World, enter, handedIn, openAs, tab } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const order = (page: Page) => page.getByTestId('learning-order');

/** Follow a deck from the box in the learning order. */
async function follow(page: Page, title: string): Promise<void> {
  await order(page).getByText('Choose a deck', { exact: true }).click();
  const kept = handedIn(page);
  await page.getByRole('radio', { name: new RegExp(`^${title}`) }).click();
  await kept;
}

test('new cards come from the learning order, from where the learner starts', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'My order', true);
  await openAs(page, student, '#/myDecks');

  await expect(order(page)).toContainText('An order says which kanji come one after another');
  await follow(page, 'My order');
  await expect(button(page, 'Lesson 1: 0 % known, you are here')).toBeVisible();
  await button(page, 'Lesson 4: 0 % known').click();
  const kept = handedIn(page);
  await button(page, 'Start from Lesson 4').click();
  await kept;
  await expect(button(page, 'Lesson 4: 0 % known, you are here')).toBeVisible();

  // The first of Learn new is the first kanji of that lesson.
  await page.goto('/#/decks');
  await page.reload();
  await page.getByText('Learn new', { exact: true }).locator('xpath=ancestor::*[.//*[@role="button"]][1]').getByRole('button').last().click();
  await expect(page.getByText('四', { exact: true }).first()).toBeVisible();
});

test('own decks are found, practised and deleted on one page', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'Another');
  const kept = await world.deck(student, 'Kept');
  const gone = await world.deck(student, 'Unwanted');
  await openAs(page, student, '#/myDecks');

  // One entry in the menu; what used to have its own is behind Add.
  await expect(page.getByRole('link', { name: 'Decks', exact: true })).toBeVisible();
  for (const name of ['Add a word', 'Deck builder', 'Import a deck']) {
    await expect(page.getByRole('link', { name, exact: true })).toHaveCount(0);
  }
  await button(page, 'Add').click();
  for (const name of ['Add a word', 'New deck', 'Import a deck']) await expect(button(page, name)).toBeVisible();
  // Only a dialog that has faded in has the role, and only then does Escape close it.
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');

  await expect(page.getByTestId(`deck-${kept.id}`)).toContainText('0 % known');
  await page.getByPlaceholder('Search decks').fill('unw');
  await expect(page.getByTestId(`deck-${kept.id}`)).toHaveCount(0);
  await page.getByTestId(`deck-${gone.id}`).getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByText(/Devices drop their copy/)).toBeVisible();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByTestId(`deck-${gone.id}`)).toHaveCount(0);
  expect((await world.decks(student)).filter((deck) => deck.is_owner).map((deck) => deck.title).sort()).toEqual(['Another', 'Kept']);

  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByPlaceholder('Search decks').fill('');
  await expect(page.getByPlaceholder('Search decks')).toHaveValue('');
  await page.getByTestId(`deck-${kept.id}`).getByRole('button', { name: 'Practise' }).click();
  await expect(page.getByRole('radio', { name: /Kept/ })).toBeChecked();
  await expect(page.getByRole('radio', { name: /Another/ })).not.toBeChecked();
});

test('in a class its order is the ground, and its decks are shared ones', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher, 'Class deck');
  const mine = await world.deck(student, 'My own words');
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, [deck.keys[2]]);
  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  await page.goto('/#/myDecks');

  await expect(order(page)).toContainText('Learning order of the class The class');
  await expect(button(page, 'Lesson 3: 0 % known, you are here')).toBeVisible();
  await expect(button(page, 'Change')).toHaveCount(0);
  await expect(page.getByTestId(`deck-${mine.id}`)).toContainText('2 of its 5 kanji are behind you');

  await tab(page, 'Shared decks').click();
  await expect(page.getByText('From the class The class', { exact: true })).toBeVisible();
  await expect(page.getByTestId(`deck-${deck.id}`)).toContainText('your order');
  await expect(page.getByTestId(`deck-${deck.id}`).getByRole('button', { name: 'Delete' })).toHaveCount(0);
});
