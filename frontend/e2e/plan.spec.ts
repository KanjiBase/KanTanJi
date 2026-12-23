import { expect, test } from '@playwright/test';

import { World, enter, expectIn, lessons, openAs, tab } from './world';

test('a class made from an ordering comes with its plan, which goes on from there', async ({ page, request }) => {
  const world = new World(request);
  const teacher = await world.account('teacher');
  await world.deck(teacher, 'Numbers to follow');

  await openAs(page, teacher, '#/classes');
  await page.getByRole('button', { name: 'Create a class' }).first().click();
  await page.getByLabel('Class name').fill('Made from numbers');
  await page.getByRole('button', { name: 'Ordering', exact: true }).click();
  await page.getByRole('radio', { name: /Numbers to follow/ }).click();
  await page.getByLabel('To', { exact: true }).fill('4');
  await expect(page.getByText('一 – 四, 4 kanji')).toBeVisible();
  await page.getByRole('radio', { name: 'By kanji' }).click();
  await page.getByLabel('Kanji in a unit').fill('2');
  await page.getByRole('radio', { name: 'Right away' }).click();
  await expect(page.getByText('Units: 2')).toBeVisible();
  await page.getByRole('button', { name: 'Create a class' }).last().click();

  await expectIn(page, 'Made from numbers');
  await expect(page.getByText('一二', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('三四', { exact: true }).first()).toBeVisible();

  // The range grows in the settings, and the next unit takes what is new.
  await tab(page, 'Settings').click();
  await page.getByLabel('To', { exact: true }).fill('');
  await page.getByRole('button', { name: 'Save ordering' }).click();
  await expect(page.getByText('Saved', { exact: false })).toBeVisible();
  await tab(page, 'Plan').click();
  await expect(page.getByText('Kanji not planned yet: 1')).toBeVisible();
  await page.getByRole('button', { name: 'Add next unit' }).click();
  await expect(page.getByText('五', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Kanji not planned yet', { exact: false })).toBeHidden();
});

test('a step that waits opens for the student once the one before it is done', async ({ page, request, browser }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.unit(teacher, room, 'Week 1', [
    lessons(deck.id, deck.keys),
    { kind: 'note', title: 'The reward', settings: { text: 'Well counted' } },
  ]);

  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  await page.getByRole('button', { name: 'Edit: The reward' }).click();
  await page.getByRole('button', { name: 'Open after something, or later' }).click();
  await page.getByRole('button', { name: 'Opens after' }).click();
  await page.getByRole('checkbox', { name: /Any exercise/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText(/^After: Any exercise/)).toBeVisible();
  await expect(page.getByText('Waiting for it: 1')).toBeVisible();

  // What is waited for cannot be moved behind what waits.
  await page.getByRole('button', { name: 'Actions: The reward' }).click();
  await page.getByRole('button', { name: 'Move up' }).click();
  await expect(page.getByText('has to come before it', { exact: false })).toBeVisible();

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await openAs(theirs, student, '#/classes');
  await enter(theirs, 'The class');
  await expect(theirs.getByText('The reward')).toBeVisible();
  await expect(theirs.getByText(/^After: Any exercise/)).toBeVisible();
  await expect(theirs.getByText('Well counted')).toBeHidden();
  await world.practise(student, deck.id, 100);
  await theirs.reload();
  await expect(theirs.getByText('Well counted')).toBeVisible();
  await context.close();
});

test('steps are duplicated, moved to another unit and deleted in place', async ({ page, request }) => {
  const world = new World(request);
  const teacher = await world.account('teacher');
  const room = await world.room(teacher, 'The class');
  await world.unit(teacher, room, 'Week 1', [{ kind: 'note', title: 'Bring a brush', settings: {} }]);
  await world.unit(teacher, room, 'Week 2', [], null);

  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  const brush = page.getByRole('button', { name: 'Edit: Bring a brush' });
  const actions = page.getByRole('button', { name: 'Actions: Bring a brush' });
  await actions.click();
  await page.getByRole('button', { name: 'Duplicate' }).click();
  await expect(brush).toHaveCount(2);

  await actions.first().click();
  await page.getByRole('button', { name: 'Move to unit…' }).click();
  await page.getByRole('radio', { name: 'Week 2' }).click();
  await expect(brush).toHaveCount(1);
  await page.getByRole('button', { name: 'Show: Week 2' }).click();
  await expect(brush).toHaveCount(2);

  await actions.first().click();
  await page.getByRole('button', { name: 'Delete: Bring a brush' }).click();
  await page.getByRole('button', { name: 'Delete', exact: true }).last().click();
  await expect(brush).toHaveCount(1);
});
