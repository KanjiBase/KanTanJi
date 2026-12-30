import { expect, test, type Page } from '@playwright/test';

import { World, enter, handedIn, openAs, openCustom } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

async function rate(page: Page, answer: string): Promise<void> {
  await button(page, 'Show the answer').click();
  await button(page, answer).click();
}

/** A student in a class that studies the whole deck of ten words, and with `kanji` of what its kanji mean, to draw them. */
async function learner(page: Page, world: World, { kanji = false } = {}) {
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher, 'Numbers', kanji);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, deck.keys);
  return { student, deck };
}

async function setSize(page: Page, size: number): Promise<void> {
  await page.getByRole('button', { name: /^Today: how many/ }).click();
  await page.getByRole('radio', { name: String(size), exact: true }).click();
  await button(page, 'Done').click();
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

test('coming back after weeks shows no pile, only a small set', async ({ page, request }) => {
  const world = new World(request);
  const { student, deck } = await learner(page, world);
  await world.cards(student, deck.id, 10, 29);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');

  for (const hash of ['#/decks', '#/home']) {
    await page.goto(`/${hash}`);
    const today = page.getByTestId('today');
    await expect(today.getByRole('button', { name: 'Start' })).toBeVisible();
    // The bars, on Practise alone, count what is known; nothing counts what waits.
    const bars = hash === '#/decks' ? 'What you know, and how firmly0New10Learning0Settling0Firm0You know it' : '';
    await expect(today).toHaveText(`Today${bars}A small set, about 3 min.StartFlash cards▾10 questions▾`);
  }
  await page.goto('/#/decks');
  await expect(button(page, 'Custom practice…')).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/\bdue\b|overdue|behind|missed|waiting/i);
  await setSize(page, 5);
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
  await button(page, 'Start practice').click();
  await expect(page).toHaveURL(/#\/quiz/);

  await page.goto('/#/decks');
  await openCustom(page);
  await page.getByRole('checkbox', { name: /Flash cards: recall/ }).click();
  await page.getByRole('checkbox', { name: /Pick the meaning/ }).click();
  await button(page, 'Start practice').click();
  await expect(page).toHaveURL(/#\/review/);
  await expect(page.getByText('1 of 10', { exact: true })).toBeVisible();
  await expect(page.getByTestId('card-meaning')).toBeVisible();
});

test('the exercise of a set is a tap away, and remembered', async ({ page, request }) => {
  const world = new World(request);
  const { student, deck } = await learner(page, world);
  await world.cards(student, deck.id, 10, 29);
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');

  const today = page.getByTestId('today');
  await button(page, 'Today: practise with Flash cards. Change').click();
  await page.getByRole('radio', { name: /Type the reading/ }).click();
  const saved = handedIn(page);
  await button(page, 'Done').click();
  await expect(button(page, 'Today: practise with Type the reading. Change')).toBeVisible();
  await saved;
  await page.reload();
  await expect(button(page, 'Today: practise with Type the reading. Change')).toBeVisible();

  await setSize(page, 5);
  await button(page, 'Start').click();
  await expect(page).toHaveURL(/#\/quiz/);
  for (let question = 0; question < 5; question += 1) {
    await page.getByRole('textbox').fill('ち');
    await page.keyboard.press('Enter');
    await page.getByRole('button', { name: /^(Next|See results|Finish)/ }).click();
  }
  // The server took every answer as one of this exercise.
  await expect.poll(async () => (await world.schedule(student)).states.filter((state) => state.skill === 'reading').length).toBe(5);
  await page.goto('/#/decks');
  await expect(page.getByText('Done for today.', { exact: true })).toBeVisible();
});

/** Draw a line of the stroke data with the mouse; its square is the pad. */
async function draw(page: Page, line: [number, number][]): Promise<void> {
  const pad = page.getByTestId('drawing-pad');
  await pad.scrollIntoViewIfNeeded();
  const box = (await pad.boundingBox())!;
  const at = ([x, y]: [number, number]) => [box.x + (x / 1024) * box.width, box.y + ((900 - y) / 1024) * box.height] as const;
  await page.mouse.move(...at(line[0]));
  await page.mouse.down();
  for (const point of line.slice(1)) await page.mouse.move(...at(point), { steps: 6 });
  await page.mouse.up();
}

test('a kanji is drawn stroke by stroke, also offline, and rated by the learner', async ({ page, request, context }) => {
  const world = new World(request);
  const { student } = await learner(page, world, { kanji: true });
  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  await button(page, 'Start: Draw kanji').click();
  await expect(page.getByText('Write this kanji.')).toBeVisible();
  // The first in the deck; its strokes came with the sync. The spinner before them is an svg too, without a path.
  await expect(page.getByTestId('drawing-pad').locator('svg path').first()).toBeAttached();
  await context.setOffline(true);
  const strokes = ((await (await request.get('/api/v1/strokes', { params: { characters: '一' } })).json()) as
    { characters: Record<string, { medians: [number, number][][] }> }).characters['一'].medians;

  // The wrong way round is not it: nothing is said, and nothing stops the learner.
  await draw(page, [...strokes[0]].reverse());
  await expect(button(page, 'Show the answer')).toBeVisible();
  await expect(button(page, 'Undo')).toBeDisabled();
  for (const stroke of strokes) await draw(page, stroke);
  // Whole: the card turns over by itself.
  await button(page, 'Almost').click();

  // The next is there offline too, and need not be drawn.
  await expect(page.getByTestId('drawing-pad').locator('svg path').first()).toBeAttached();
  await button(page, 'Stop here').click();
  await expect(page.getByText('Cards you looked at: 1.', { exact: false })).toBeVisible();
  await context.setOffline(false);
  // A sync cut off by going offline may report it only once back; the server is then asked again after 15 s.
  await expect
    .poll(async () => (await world.schedule(student)).states, { timeout: 30_000 })
    .toMatchObject([{ item: 'kanji:一', skill: 'writing' }]);
});
