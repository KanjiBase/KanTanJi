import { expect, test, type Page } from '@playwright/test';

import { World, enter, expectLessons, lessons, openAs, tab } from './world';

/** `YYYY-MM-DD HH:MM` on this machine's clock, as the forms take it. */
function typed(when: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0');
  return `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())} ${pad(when.getHours())}:${pad(when.getMinutes())}`;
}

const opensLines = (page: Page) => page.getByText(/^Opens (Mon|Tue|Wed|Thu|Fri|Sat|Sun) /);

test('a unit opens by itself on a page left open, and Practise moves on with it', async ({ page, request }) => {
  test.slow();
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.unit(teacher, room, 'Week 1', [lessons(deck.id, deck.keys.slice(0, 2))], -60);
  const second = await world.unit(teacher, room, 'Week 2', [lessons(deck.id, [deck.keys[2]])], 25);
  await world.homework(teacher, room, deck.id, 'Count in week two', second);
  await world.unit(teacher, room, 'Week 3', [{ kind: 'note', settings: { text: 'Bring a brush' } }], null);

  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  await expect(page.getByText('Now', { exact: true })).toHaveCount(1);
  await expect(page.getByText('Lesson 1, Lesson 2', { exact: true })).toBeVisible();
  // Closed: a title and when, nothing of what is in it.
  await expect(page.getByText('Week 2', { exact: true })).toBeVisible();
  await expect(opensLines(page)).toHaveCount(1);
  await expect(page.getByText('Week 3', { exact: true })).toBeVisible();
  await expect(page.getByText('Date not set yet')).toBeVisible();
  await expect(page.getByText('Count in week two')).toBeHidden();

  // Nothing is touched while it opens.
  await expect(page.getByText('Count in week two')).toBeVisible({ timeout: 50_000 });
  await expect(page.getByText('Bring a brush')).toBeHidden();
  await page.goto('/#/decks');
  await expectLessons(page, [3]);
});

test('a student practises and starts homework from the unit', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  const unit = await world.unit(teacher, room, 'Week 1', [
    lessons(deck.id, deck.keys.slice(0, 2)),
    { kind: 'note', title: 'Textbook', settings: { text: 'Page 24', url: 'https://example.org/24' } },
  ]);
  await world.homework(teacher, room, deck.id, 'In the unit', unit);
  await world.homework(teacher, room, deck.id, 'Outside of it');

  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  await expect(page.getByText('Page 24')).toBeVisible();
  await expect(page.getByRole('link', { name: 'https://example.org/24' })).toBeVisible();
  await expect(page.getByText('Also to do')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toHaveCount(1);
  await page.getByRole('button', { name: 'Open: In the unit' }).click();
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toHaveCount(2);
  await page.getByRole('button', { name: /^Practise: / }).click();
  await expect(page).toHaveURL(/#\/quiz/);
});

test('a teacher builds a curriculum, moves it and deletes a unit', async ({ page, request }) => {
  test.slow();
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher, 'Numbers to study');
  const room = await world.room(teacher, 'The class', [student]);

  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  await page.getByRole('button', { name: 'Plan from an ordering' }).click();
  await page.getByRole('button', { name: 'Ordering', exact: true }).click();
  await page.getByRole('radio', { name: /Numbers to study/ }).click();
  await page.getByLabel('Lessons in a unit').fill('2');
  await page.getByLabel('The first opens at').fill('soon');
  await expect(page.getByText('That is not a date and time we understand.', { exact: false })).toBeVisible();
  await page.getByLabel('The first opens at').fill(typed(new Date(Date.now() + 3 * 86_400_000)));
  // The teacher's own deck can be practised already, and that is said.
  await expect(page.getByText('Only the unit is locked', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Add 3 units' }).click();
  await expect(opensLines(page)).toHaveCount(3);

  const before = await opensLines(page).allTextContents();
  await page.getByRole('button', { name: 'Actions: Lesson 3 – Lesson 4' }).click();
  await page.getByRole('button', { name: 'Move Lesson 3 – Lesson 4 and the later units a week later' }).click();
  await expect(opensLines(page).nth(1)).not.toHaveText(before[1]);
  const after = await opensLines(page).allTextContents();
  expect(after[0]).toBe(before[0]);
  expect(after.map((line) => line.slice(0, 9))).toEqual(before.map((line) => line.slice(0, 9)));

  // New homework from a unit goes into it.
  await page.getByRole('button', { name: 'Show: Lesson 5' }).click();
  await page.getByRole('button', { name: 'Add step: Lesson 5' }).click();
  await page.getByRole('button', { name: 'Homework', exact: true }).click();
  await page.getByRole('button', { name: 'New homework', exact: true }).click();
  await expect(page.getByText('Goes into the unit “Lesson 5”', { exact: false })).toBeVisible();
  await page.goto('/#/classes');

  // Deleting a unit that holds some asks what becomes of it.
  const unit = await world.unit(teacher, room, 'Last one', [], null);
  await world.homework(teacher, room, deck.id, 'Count along', unit);
  await page.reload();
  await page.getByRole('button', { name: 'Actions: Last one' }).click();
  await page.getByRole('button', { name: 'Delete: Last one' }).click();
  await page.getByRole('button', { name: 'Keep homework and tests' }).click();
  await expect(page.getByText('Last one', { exact: true })).toBeHidden();
  await tab(page, 'Work').click();
  await expect(page.getByText('Count along')).toBeVisible();

  // On a phone nothing runs off the screen.
  await tab(page, 'Plan').click();
  await page.setViewportSize({ width: 390, height: 800 });
  await expect(page.getByRole('button', { name: 'Actions: Lesson 5' })).toBeVisible();
  for (const button of await page.getByRole('button', { name: /Lesson/ }).all()) {
    const box = (await button.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(390);
  }
});

test('a teacher copies a class to a new term on the same weekdays', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'Spring', [student]);
  const week = 7 * 86_400;
  const items = [lessons(deck.id, [deck.keys[0]])];
  const first = await world.unit(teacher, room, 'Week 1', items, -4 * week);
  await world.unit(teacher, room, 'Week 2', items, -3 * week);
  await world.homework(teacher, room, deck.id, 'Count', first);

  await openAs(page, teacher, '#/classes');
  await page.getByRole('button', { name: 'Copy Spring', exact: true }).click();
  await page.getByLabel('Name of the new class').fill('Autumn');
  const start = new Date(Date.now() + 30 * 86_400_000);
  await page.getByLabel('The new class starts on').fill('2027-02-30');
  await expect(page.getByText('That is not a day we understand.', { exact: false })).toBeVisible();
  await page.getByLabel('The new class starts on').fill(typed(start).slice(0, 10));
  await page.getByRole('button', { name: 'Preview dates' }).click();

  // Every new date falls on the weekday of the old one.
  const lines = page.getByText(/^was .* · now /);
  await expect(lines).toHaveCount(2);
  for (const line of await lines.allTextContents()) {
    const [, was, now] = /^was (\w+) .* · now (\w+) /.exec(line)!;
    expect(now).toBe(was);
  }
  // A date can be changed by hand; one that has passed is pointed out.
  const second = page.getByLabel('Opens at: Week 2');
  const planned = await second.inputValue();
  await second.fill('2020-01-07 09:00');
  await expect(page.getByText('This is already in the past.')).toBeVisible();
  await second.fill('whenever');
  await expect(page.getByRole('button', { name: 'Create', exact: true })).toBeDisabled();
  await second.fill(planned);
  await page.getByRole('button', { name: 'Create', exact: true }).click();

  await expect(page.getByText('Created Autumn.')).toBeVisible();
  await expect(page.getByText('Students: 0')).toBeVisible();
  await expect(opensLines(page)).toHaveCount(2);
  await page.getByRole('button', { name: 'Show: Week 1' }).click();
  await expect(page.getByRole('button', { name: 'Edit: Count' })).toBeVisible();
  await page.reload();
  await expect(page.getByText('Week 2', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'All classes', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Enter Spring' })).toBeVisible();
});

test('what is done shows to the student, and to the teacher who has finished', async ({ page, request, browser }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.unit(teacher, room, 'Week 1', [lessons(deck.id, deck.keys)]);

  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  const words = page.getByText(/^Words answered right: /);
  await expect(words).toHaveText(/: 0 of \d+$/);
  const total = Number((await words.textContent())!.split(' ').pop());
  await expect(page.getByText('Done: 0 of 1')).toBeVisible();
  await world.practise(student, deck.id, 1);
  await page.reload();
  await expect(words).toHaveText(`Words answered right: 1 of ${total}`);
  await world.practise(student, deck.id, total);
  await page.reload();
  await expect(page.getByText('✓ Done')).toBeVisible();

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await openAs(theirs, teacher, '#/classes');
  await enter(theirs, 'The class');
  await expect(theirs.getByText('Finished by 1 of 1 students')).toBeVisible();
  await context.close();
});
