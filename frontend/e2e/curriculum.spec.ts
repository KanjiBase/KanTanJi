import { expect, test, type Page } from '@playwright/test';

import { World, enter, expectLessons, openAs } from './world';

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
  const lessons = (...keys: string[]) => ({ kind: 'lessons', deck_id: deck.id, lesson_keys: keys });
  await world.unit(teacher, room, 'Week 1', [lessons(deck.keys[0], deck.keys[1])], -60);
  const second = await world.unit(teacher, room, 'Week 2', [lessons(deck.keys[2])], 25);
  await world.homework(teacher, room, deck.id, 'Count in week two', second);
  await world.unit(teacher, room, 'Week 3', [{ kind: 'note', text: 'Bring a brush' }], null);

  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  await expect(page.getByText('Now: Week 1', { exact: true })).toBeVisible();
  await expect(page.getByText('Lesson 1, Lesson 2', { exact: true })).toBeVisible();
  // Closed: a title and when, nothing of what is in it.
  await expect(page.getByText('🔒 Week 2')).toBeVisible();
  await expect(opensLines(page)).toHaveCount(1);
  await expect(page.getByText('🔒 Week 3')).toBeVisible();
  await expect(page.getByText('Date not set yet')).toBeVisible();
  await expect(page.getByText('Count in week two')).toBeHidden();

  // Nothing is touched while it opens.
  await expect(page.getByText('Now: Week 2', { exact: true })).toBeVisible({ timeout: 50_000 });
  await expect(page.getByText('Count in week two')).toBeVisible();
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
    { kind: 'lessons', deck_id: deck.id, lesson_keys: [deck.keys[0], deck.keys[1]] },
    { kind: 'note', title: 'Textbook', text: 'Page 24', url: 'https://example.org/24' },
  ]);
  await world.homework(teacher, room, deck.id, 'In the unit', unit);
  await world.homework(teacher, room, deck.id, 'Outside of it');

  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  await expect(page.getByText('Page 24')).toBeVisible();
  await expect(page.getByRole('link', { name: 'https://example.org/24' })).toBeVisible();
  await expect(page.getByText('Also to do')).toBeVisible();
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
  await page.getByRole('button', { name: 'Build from a course' }).click();
  await page.getByRole('button', { name: 'Course or deck' }).click();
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
  await page.getByRole('button', { name: 'Move Lesson 3 – Lesson 4 and the later units a week later' }).click();
  await expect(opensLines(page).nth(1)).not.toHaveText(before[1]);
  const after = await opensLines(page).allTextContents();
  expect(after[0]).toBe(before[0]);
  expect(after.map((line) => line.slice(0, 9))).toEqual(before.map((line) => line.slice(0, 9)));

  // New homework from a unit goes into it.
  await page.getByRole('button', { name: 'New homework: Lesson 5' }).click();
  await expect(page.getByText('Goes into the unit “Lesson 5”', { exact: false })).toBeVisible();
  await page.goto('/#/classes');

  // Deleting a unit that holds some asks what becomes of it.
  const unit = await world.unit(teacher, room, 'Last one', [], null);
  await world.homework(teacher, room, deck.id, 'Count along', unit);
  await page.reload();
  await expect(page.getByText('Homework: 1', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Delete: Last one' }).click();
  await page.getByRole('button', { name: 'Keep homework and tests' }).click();
  await expect(page.getByText('🔒 Last one')).toBeHidden();
  await page.getByRole('radio', { name: 'Homework', exact: true }).click();
  await expect(page.getByText('Count along')).toBeVisible();

  // On a phone nothing runs off the screen.
  await page.getByRole('radio', { name: 'Curriculum', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 800 });
  await expect(page.getByRole('button', { name: 'Delete: Lesson 5' })).toBeVisible();
  for (const button of await page.getByRole('button', { name: /Lesson/ }).all()) {
    const box = (await button.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(390);
  }
});
