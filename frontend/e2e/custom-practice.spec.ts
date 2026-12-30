import { expect, test, type Page } from '@playwright/test';

import { World, handedIn, openAs, openCustom } from './world';

const button = (page: Page, name: string | RegExp) => page.getByRole('button', { name, exact: typeof name === 'string' });
const summary = (page: Page) => page.getByTestId('practice-summary');

/** Turn and rate a card, or answer a question anyhow, whichever is on. */
async function step(page: Page): Promise<'card' | 'question'> {
  const show = button(page, 'Show the answer');
  const typed = page.getByRole('textbox');
  await expect(show.or(typed).first()).toBeVisible();
  if (await show.isVisible()) {
    await show.click();
    await button(page, 'Got it').click();
    return 'card';
  }
  await typed.fill('あ');
  await typed.press('Enter');
  await button(page, /^(Next question|See results)$/).click();
  return 'question';
}

test('several exercises out of several decks go by turns in one practice', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'First', true);
  await world.deck(student, 'Second', true);
  await openAs(page, student, '#/decks');

  await openCustom(page);
  await page.getByRole('checkbox', { name: /Type the reading/ }).click();
  await page.getByRole('checkbox', { name: /Flash cards: meaning/ }).click();
  await page.getByRole('checkbox', { name: /Pick the meaning/ }).click();
  await button(page, 'Next').click();
  // Nothing is chosen for somebody who has not said what they learn.
  await expect(page.getByText('Choose at least one deck.')).toBeVisible();
  await page.getByRole('checkbox', { name: 'First', exact: true }).click();
  await button(page, 'Show the decks of Second').click();
  await page.getByRole('checkbox', { name: 'Lesson 2', exact: true }).last().click();
  await button(page, 'Next').click();
  await button(page, 'Next').click();
  await page.getByLabel(/^Another number/).fill('12');
  await expect(summary(page)).toContainText('Type the reading + Flash cards: meaning · First, Lesson 2 · 12 questions');
  await button(page, 'Start practice').click();

  const handed: string[] = [];
  page.on('request', (one) => {
    if (one.url().endsWith('/api/v1/sync')) handed.push(one.postData() ?? '');
  });
  const seen = new Set<string>();
  for (let place = 1; place <= 12; place += 1) {
    await expect(page.getByText(`Question ${place} of 12`, { exact: true })).toBeVisible();
    seen.add(await step(page));
  }
  expect([...seen].sort()).toEqual(['card', 'question']);
  await expect(page.getByText(/^Flash cards looked at: \d+\.$/)).toBeVisible();
  // The server takes both kinds, each handed in by itself.
  await expect.poll(async () => (await world.schedule(student)).states.length).toBe(12);
  expect(handed.join('').match(/"kind":"practice.finished"/g)?.length).toBe(2);
});

test('a practice is saved under a name, and started and changed on another device', async ({ page, request, browser }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'Words', true);
  await openAs(page, student, '#/decks');
  await openCustom(page, 'Decks');
  await page.getByRole('checkbox', { name: 'Words', exact: true }).click();
  await openCustom(page, 'How many');
  await page.getByRole('radio', { name: '5', exact: true }).click();
  await button(page, 'Save this for next time…').click();
  await page.getByLabel('Name', { exact: true }).fill('Evening');
  const kept = handedIn(page);
  await button(page, 'Save').click();
  await kept;
  await expect(page.getByText('Saved as Evening.')).toBeVisible();

  const elsewhere = await browser.newPage();
  await openAs(elsewhere, student, '#/decks');
  const tile = elsewhere.getByTestId('setup-Evening');
  await expect(tile).toContainText('5 questions');
  await button(elsewhere, 'Edit: Evening').click();
  await button(elsewhere, 'Change what it asks').click();
  await elsewhere.getByRole('tab', { name: 'How many', exact: true }).click();
  await elsewhere.getByLabel(/^Another number/).fill('7');
  await button(elsewhere, 'Save').click();
  await expect(tile).toContainText('7 questions');
  await button(elsewhere, 'Start: Evening').click();
  await expect(elsewhere.getByText('Question 1 of 7', { exact: true })).toBeVisible();
  // What was answered counts, also when it is stopped.
  await elsewhere.getByRole('button', { name: /first|second/ }).first().click();
  await button(elsewhere, 'Stop here').click();
  await expect(elsewhere.getByText(/ \/ 1$/)).toBeVisible();
  await expect.poll(async () => (await world.schedule(student)).states.length).toBe(1);
  await elsewhere.close();
});

test('a set has as many as the learner likes', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'My order', true);
  await openAs(page, student, '#/decks');
  await button(page, 'Choose').click();
  await page.getByRole('radio', { name: 'No order, only decks I choose' }).click();
  await button(page, 'Next').click();
  await page.getByRole('checkbox', { name: 'My order' }).click();
  await button(page, 'Start learning').click();
  await button(page, 'Learn new: how many, now 5. Change').click();
  await page.getByLabel(/^Another number/).fill('13');
  await button(page, 'Done').click();
  await button(page, 'Start: Learn new').click();
  await expect(page.getByText('1 of 13', { exact: true })).toBeVisible();
});
