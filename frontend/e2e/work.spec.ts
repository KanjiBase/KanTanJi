import { expect, test } from '@playwright/test';

import { World, enter, openAs, tab } from './world';

test('homework of three parts, done one after another, unlocks a test', async ({ page, request, browser }) => {
  // Two people and a whole unit of work: long, not slow.
  test.setTimeout(120_000);
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.unit(teacher, room, 'Week 1', []);

  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  // Questions need a pass mark, so in a unit they come as homework.
  await page.getByRole('button', { name: 'Add step: Week 1' }).click();
  await page.getByRole('button', { name: 'Custom questions', exact: true }).click();
  await page.getByLabel('Title', { exact: true }).fill('Know the numbers');
  await page.getByRole('button', { name: 'Add typed answer' }).click();
  await page.getByLabel('Prompt', { exact: true }).fill('一');
  await page.getByLabel('Model answer', { exact: true }).fill('いち');
  await page.getByRole('button', { name: '+ Add part' }).click();
  await page.getByRole('button', { name: 'Reading', exact: true }).click();
  await page.getByLabel(/^Text to read/).fill('一日');
  await page.getByRole('checkbox', { name: 'Students mark it as done' }).click();
  await page.getByRole('button', { name: '+ Add part' }).click();
  await page.getByRole('button', { name: 'Exercise', exact: true }).click();
  await page.getByRole('button', { name: 'Words from' }).click();
  await page.getByRole('radio', { name: deck.title }).click();
  await expect(page.getByText(/^Words to practise: 10/)).toBeVisible();
  await page.getByRole('radio', { name: 'One after another' }).click();
  await page.getByRole('button', { name: 'Set homework' }).click();
  await expect(page.getByText('Know the numbers')).toBeVisible();

  // A test drawn from the deck, which waits for the homework.
  await page.getByRole('button', { name: 'Add step: Week 1' }).click();
  await page.getByRole('button', { name: 'Test', exact: true }).click();
  await page.getByRole('button', { name: 'New test', exact: true }).click();
  await page.getByLabel('Test title').fill('The numbers test');
  await page.getByRole('button', { name: 'Draw from a deck' }).click();
  await page.getByRole('button', { name: 'Words from' }).click();
  await page.getByRole('radio', { name: deck.title }).click();
  await page.getByLabel('Questions to draw').fill('3');
  await page.getByRole('button', { name: 'Add these questions' }).click();
  await expect(page.getByRole('button', { name: /^Edit: Question/ })).toHaveCount(3);
  await page.getByRole('radio', { name: 'Right after handing in' }).click();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Edit: The numbers test' }).click();
  await page.getByRole('button', { name: 'Open after something, or later' }).click();
  await page.getByRole('button', { name: 'Opens after' }).click();
  await page.getByRole('checkbox', { name: /Know the numbers/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText(/^After: Know the numbers/)).toBeVisible();

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await openAs(theirs, student, '#/classes');
  await enter(theirs, 'The class');
  await expect(theirs.getByText(/^After: Know the numbers/)).toBeVisible();
  await theirs.getByRole('button', { name: 'Open: Know the numbers' }).click();
  await expect(theirs.getByText('Opens once the parts before it are done')).toHaveCount(2);
  await theirs.getByRole('button', { name: 'Start: Custom questions' }).click();
  await theirs.getByRole('textbox').fill('いち');
  await theirs.getByRole('button', { name: 'Hand in' }).click();
  await theirs.getByRole('button', { name: 'Hand in' }).last().click();
  await expect(theirs.getByText('1 / 1', { exact: true }).first()).toBeVisible();

  await theirs.goto('/#/classes');
  await tab(theirs, 'Work').click();
  await expect(theirs.getByText('Parts done: 1 of 3')).toBeVisible();
  await theirs.getByRole('button', { name: 'Mark as done: Reading' }).click();
  await expect(theirs.getByText('Parts done: 2 of 3')).toBeVisible();
  await theirs.getByRole('button', { name: /^Start: / }).click();
  for (let left = 10; left > 0; left -= 1) {
    // Every meaning says which kanji it is of.
    const prompt = theirs.getByText(/^[一二三四五]日?$/).first();
    const word = (await prompt.innerText()).trim();
    const meaning = `${word.length > 1 ? 'second' : 'first'} ${'一二三四五'.indexOf(word[0]) + 1}`;
    await theirs.getByText(meaning, { exact: true }).click();
    await theirs.getByRole('button', { name: left > 1 ? 'Next question' : 'See results' }).click();
  }
  await expect(theirs.getByText('10 / 10', { exact: true }).first()).toBeVisible();
  await theirs.goto('/#/classes');
  await tab(theirs, 'Plan').click();
  await theirs.getByRole('button', { name: 'Open: The numbers test' }).click();
  await expect(theirs.getByRole('button', { name: 'Start', exact: true })).toBeVisible();
  await context.close();
});

test('a test shows a passage with the questions about it, and changes keep the rest', async ({ page, request, browser }) => {
  test.setTimeout(90_000);
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  await world.room(teacher, 'The class', [student]);

  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  await tab(page, 'Work').click();
  await page.getByRole('button', { name: 'New test' }).click();
  await page.getByLabel('Test title').fill('On a tale');
  await page.getByRole('button', { name: 'Add multiple choice' }).click();
  await page.getByLabel('Prompt', { exact: true }).fill('Who lived there?');
  await page.getByPlaceholder('Answer option').nth(0).fill('An old man');
  await page.getByRole('radio', { name: 'Right after handing in' }).click();
  // The other option is still empty.
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('A question is not finished', { exact: false }).first()).toBeVisible();
  await page.getByPlaceholder('Answer option').nth(1).fill('A bear');
  await page.getByRole('button', { name: '+ Add part' }).click();
  await page.getByRole('button', { name: 'Reading', exact: true }).click();
  await page.getByLabel(/^Text to read/).fill('むかしむかし、おじいさんがいました。');
  await page.getByRole('button', { name: 'Actions: Reading' }).click();
  await page.getByRole('button', { name: 'Move up: Reading' }).click();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('1 questions · 1 points')).toBeVisible();

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await openAs(theirs, student, '#/classes');
  await enter(theirs, 'The class');
  await theirs.getByRole('button', { name: 'Start', exact: true }).click();
  await expect(theirs.getByText('むかしむかし、おじいさんがいました。')).toBeVisible();
  await theirs.getByRole('button', { name: 'Hide the materials' }).click();
  await expect(theirs.getByText('むかしむかし、おじいさんがいました。')).toBeHidden();
  await expect(theirs.getByText('Who lived there?')).toBeVisible();
  await expect(theirs.getByText('Choose the answer')).toBeVisible();
  await context.close();

  // Opened again, it has both parts, and leaving it alone asks nothing.
  await page.getByRole('button', { name: 'Edit', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Edit: Reading' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Edit: Custom questions' })).toBeVisible();
  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByText('On a tale')).toBeVisible();
});

test('a plan can come with homework in every unit', async ({ page, request }) => {
  const world = new World(request);
  const teacher = await world.account('teacher');
  await world.deck(teacher, 'Numbers with homework');
  await openAs(page, teacher, '#/classes');
  await page.getByRole('button', { name: 'Create a class' }).first().click();
  await page.getByLabel('Class name').fill('With homework');
  await page.getByRole('button', { name: 'Ordering', exact: true }).click();
  await page.getByRole('radio', { name: /Numbers with homework/ }).click();
  await page.getByRole('radio', { name: 'Right away' }).click();
  await page.getByRole('checkbox', { name: 'Homework in every unit' }).click();
  await page.getByRole('checkbox', { name: 'Tests', exact: true }).click();
  await page.getByLabel('Units per test').fill('5');
  await expect(page.getByText('Units: 5')).toBeVisible();
  await page.getByRole('button', { name: 'Create a class' }).last().click();
  await expect(page.getByText('Test: Lesson 1 – Lesson 5')).toHaveCount(0);
  await tab(page, 'Work').click();
  await expect(page.getByText('Homework: Lesson 1')).toBeVisible();
  await expect(page.getByText('Test: Lesson 1 – Lesson 5')).toBeVisible();
});

test('on a phone the fields of the editor are under one another', async ({ page, request }) => {
  const world = new World(request);
  const teacher = await world.account('teacher');
  await world.room(teacher, 'The class');
  await page.setViewportSize({ width: 390, height: 800 });
  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  await tab(page, 'Work').click();
  await page.getByRole('button', { name: 'New homework' }).click();
  await expect(page.getByLabel('Title', { exact: true })).toBeVisible();
  const title = await page.getByLabel('Title', { exact: true }).boundingBox();
  const instructions = await page.getByLabel(/^Instructions/).boundingBox();
  const classes = await page.getByRole('button', { name: 'Set for these classes' }).boundingBox();
  expect(classes!.y).toBeGreaterThan(title!.y + title!.height);
  expect(instructions!.y).toBeGreaterThan(classes!.y + classes!.height);
});
