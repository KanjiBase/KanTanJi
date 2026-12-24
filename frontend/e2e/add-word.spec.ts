import { expect, test, type Page } from '@playwright/test';

import { World, openAs } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

/** KanjiBase's answer, as these tests need no word to be in it. */
const answer = (page: Page, words: object[]) =>
  page.route('**/api/v1/words/lookup?*', (route) => route.fulfill({ json: { words, readings: [] } }));

const added = (page: Page) =>
  page.waitForResponse(
    (response) =>
      response.url().endsWith('/api/v1/sync') && (response.request().postData() ?? '').includes('word.add') && response.ok(),
  );

test('the first word makes a deck, which is offered for the next', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await answer(page, []);
  await openAs(page, student, '#/addWord');

  await page.getByLabel('Word', { exact: true }).fill('火山');
  await expect(page.getByText(/KanjiBase has no such word/)).toBeVisible();
  await expect(button(page, 'Add to the deck')).toBeDisabled();
  // Romaji does for the reading.
  await page.getByLabel('Reading', { exact: true }).fill('kazan');
  await page.getByLabel(/^Meaning/).fill('volcano');
  await expect(page.getByLabel('Name of the new deck')).toHaveValue('My words');
  const first = added(page);
  await button(page, 'Add to the deck').click();
  await first;
  await expect(page.getByText('火山 was added to My words.')).toBeVisible();

  const mine = async () => (await world.decks(student)).filter((deck) => deck.is_owner);
  await expect.poll(mine).toMatchObject([{ title: 'My words', vocab_count: 1 }]);

  // On coming back it is chosen already, and knows the word it has.
  await page.reload();
  await page.getByLabel('Word', { exact: true }).fill('火山');
  await page.getByLabel('Reading', { exact: true }).fill('かざん');
  await expect(page.getByText('火山 is already in this deck.')).toBeVisible();
  await expect(button(page, 'Add to the deck')).toBeDisabled();
});

test('a word KanjiBase has is taken from it, or kept as typed', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await answer(page, [
    {
      kb_entity_id: crypto.randomUUID(), tango: '学<がっ>校<こう>', surface: '学校', reading: 'がっこう',
      segments: [{ text: '学', ruby: 'がっ' }, { text: '校', ruby: 'こう' }],
      meanings: { en: 'school' }, labels: [], exact: true,
    },
  ]);
  await openAs(page, student, '#/addWord');
  await page.getByLabel('Word', { exact: true }).fill('学校');
  await expect(page.getByRole('radio', { name: '学校 (がっこう): school' })).toBeChecked();
  await expect(page.getByRole('radio', { name: "Use KanjiBase's" })).toBeChecked();
  await expect(page.getByLabel(/^Meaning/)).toHaveCount(0);

  await page.getByRole('radio', { name: 'Keep mine' }).click();
  await page.getByLabel(/^Meaning/).fill('where I work');
  const sent = added(page);
  await button(page, 'Add to the deck').click();
  const operations = JSON.parse((await sent).request().postData() ?? '{}').operations as { kind: string }[];
  expect(operations.find((one) => one.kind === 'word.add')).toMatchObject({ kb_choice: 'keep', meaning: 'where I work' });

  // The choice is the default from now on.
  await page.getByLabel('Word', { exact: true }).fill('学校');
  await expect(page.getByRole('radio', { name: 'Keep mine' })).toBeChecked();
});

test('a word added without a connection arrives once there is one', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await openAs(page, student, '#/addWord');
  await expect(page.getByLabel('Word', { exact: true })).toBeVisible();

  await page.route('**/api/v1/**', (route) => route.abort('internetdisconnected'));
  await page.getByLabel('Word', { exact: true }).fill('テレビ');
  await page.getByLabel(/^Meaning/).fill('television');
  await button(page, 'Add to the deck').click();
  await expect(page.getByText('Waiting to sync')).toBeVisible();
  await expect(page.getByText('テレビ · television')).toBeVisible();

  await page.unroute('**/api/v1/**');
  await page.reload();
  await expect(page.getByText('Waiting to sync')).toHaveCount(0);
  await expect.poll(async () => (await world.decks(student)).filter((deck) => deck.is_owner)).toMatchObject([
    { title: 'My words', vocab_count: 1 },
  ]);
});
