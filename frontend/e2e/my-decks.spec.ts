import { expect, test, type Page } from '@playwright/test';

import { World, enter, handedIn, openAs, tab } from './world';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const prompt = (page: Page) => page.getByTestId('learning-prompt');
const learn = (page: Page, name: string) => page.getByRole('switch', { name: `Learning ${name}`, exact: true });

/** Start Learn new, and the first thing it shows. */
async function firstNew(page: Page, kanji: string): Promise<void> {
  await page.goto('/#/decks');
  await page.reload();
  await button(page, 'Start: Learn new').click();
  await expect(page.getByText(kanji, { exact: true }).first()).toBeVisible();
}

test('the order and the kanji to start from are chosen once, and new words come from there', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  const deck = await world.deck(student, 'My order', true);
  await openAs(page, student, '#/decks');

  // Nothing new is offered before that.
  await expect(prompt(page)).toContainText('Nothing new is offered until you choose');
  await expect(button(page, 'Start: Learn new')).toHaveCount(0);
  await button(page, 'Choose').click();
  await page.getByRole('radio', { name: 'My order', exact: true }).click();
  await button(page, 'Next').click();
  await page.getByLabel('Or type the kanji').fill('四');
  await expect(page.getByText('You start from 四. Kanji before it, taken as known: 3.')).toBeVisible();
  const kept = handedIn(page);
  await button(page, 'Start learning').click();
  await kept;
  await expect(prompt(page)).toHaveCount(0);
  await firstNew(page, '四');

  // Its deck is the one being learned; another can be added.
  await page.goto('/#/myDecks');
  await expect(page.getByTestId(`order-${deck.id}`)).toContainText('you started from 四');
  await expect(learn(page, 'Lesson 4')).toBeChecked();
  await expect(learn(page, 'Lesson 5')).not.toBeChecked();
  const added = handedIn(page);
  await learn(page, 'Lesson 5').click();
  await learn(page, 'Lesson 4').click();
  await added;
  await expect(learn(page, 'Lesson 4')).not.toBeChecked();
  await firstNew(page, '五');
});

test('the order is changed only in Settings, after a warning', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await world.deck(student, 'First', true);
  await world.deck(student, 'Second', true);
  await openAs(page, student, '#/settings');
  const settings = page.getByTestId('order-settings');
  const choose = async (title: string) => {
    await page.getByRole('radio', { name: title, exact: true }).click();
    await button(page, 'Next').click();
    const kept = handedIn(page);
    await button(page, 'Start learning').click();
    await kept;
    await expect(settings).toContainText(title);
  };
  await expect(settings).toContainText('Not chosen yet');
  await settings.getByRole('button', { name: 'Choose' }).click();
  await choose('First');

  await settings.getByRole('button', { name: 'Change…' }).click();
  await expect(page.getByText(/This turns your learning around/)).toBeVisible();
  await expect(button(page, 'Change the order')).toBeDisabled();
  await page.getByLabel(/^Type “change”/).fill('change');
  await button(page, 'Change the order').click();
  await choose('Second');
  await page.goto('/#/myDecks');
  await expect(button(page, 'Change')).toHaveCount(0);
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
  await page.getByRole('tab', { name: 'Decks', exact: true }).click();
  await expect(page.getByRole('checkbox', { name: 'Kept', exact: true })).toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Another', exact: true })).not.toBeChecked();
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

  const order = page.getByTestId(`order-${deck.id}`);
  await expect(order).toContainText('Learning order of the class The class');
  await expect(order.getByTestId('unit-Lesson 3')).toContainText('the class is here');
  // The class says what is learned, and there is nothing to be asked.
  await expect(page.getByRole('switch', { name: /^Learning/ })).toHaveCount(0);
  await expect(prompt(page)).toHaveCount(0);
  await expect(page.getByTestId(`deck-${mine.id}`)).toBeVisible();

  await tab(page, 'Shared decks').click();
  await expect(page.getByText('From the class The class', { exact: true })).toBeVisible();
  await expect(page.getByTestId(`deck-${deck.id}`).getByRole('button', { name: 'Delete' })).toHaveCount(0);
});

/**
 * The order made up of a teacher's deck, as this database has no KanjiBase
 * course; what the server does is tested in `test_kanjibase_copies.py`.
 */
test('a copy of KanjiBase’s deck gives way to it, the extra words going where they are told', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const room = await world.room(teacher, 'The class', [student]);
  const order = await world.deck(teacher, 'The order', true);
  await world.studies(teacher, room, order.id, null);
  const mine = await world.deck(student, 'My copy', true);
  const asLibrary = (deck: Record<string, unknown>) => (deck.id === order.id ? { ...deck, kind: 'library', is_owner: false } : deck);
  await page.route('**/api/v1/decks', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, decks: body.decks.map(asLibrary) } });
  });
  await page.route(`**/api/v1/decks/${order.id}`, async (route) => {
    const response = await route.fetch();
    await route.fulfill(response.status() === 304 ? { response } : { response, json: asLibrary(await response.json()) });
  });
  const extra = (id: string, surface: string) => ({ id, surface, reading: surface, meanings: { en: `about ${surface}` }, linked: false });
  const text = (meaning: string) => ({ title: '一', reading: 'あ', meanings: { en: meaning } });
  await page.route(`**/api/v1/decks/${mine.id}/kanjibase`, (route) =>
    route.fulfill({
      json:
        route.request().method() === 'POST'
          ? { deck_ids: ['new'] }
          : {
              order: order.id, total: 10, matched: 9, fits: true, extras: [extra('w1', 'いぬ'), extra('w2', 'ねこ')],
              units: order.keys.slice(0, 3).map((lesson, at) => ({ deck_id: order.id, lesson, words: 3 - at, of: 3, suggested: at === 0 })),
              differences: [{ kind: 'word', mine: text('my own words'), theirs: text('first 1') }],
            },
    }),
  );
  await openAs(page, student, '#/myDecks');
  const row = page.getByTestId(`deck-${mine.id}`);
  await expect(row).toContainText('KanjiBase has this deck');
  await row.getByRole('button', { name: 'Replace…' }).click();
  await expect(page.getByText(/^The order has 9 of its 10 words/)).toBeVisible();
  await expect(learn(page, 'Lesson 1').last()).toBeChecked();
  await learn(page, 'Lesson 2').last().click();
  await button(page, 'Show what differs (1)').click();
  await expect(page.getByText('Yours: 一 · あ · my own words')).toBeVisible();

  // Nothing goes before every word has a place.
  await expect(button(page, 'Replace my deck')).toBeDisabled();
  await page.getByTestId('extra-いぬ').getByRole('radio', { name: 'New deck' }).click();
  await expect(page.getByText('Words still to decide about: 1.')).toBeVisible();
  await page.getByTestId('extra-ねこ').getByRole('radio', { name: 'Delete' }).click();
  await page.getByLabel('Name of the new deck').fill('Animals');
  const replacing = page.waitForRequest((one) => one.method() === 'POST' && one.url().endsWith('/kanjibase'));
  await button(page, 'Replace my deck').click();
  expect((await replacing).postDataJSON()).toEqual({
    move: [{ word_ids: ['w1'], to_deck: null, new_title: 'Animals' }], link: [], drop: ['w2'],
  });
  await expect(page.getByText("My copy is replaced by KanjiBase's deck.")).toBeVisible();
  await expect
    .poll(async () => ((await world.preferences(student)).activeDecks?.value as { decks: { lesson: string }[] } | undefined)?.decks.map((one) => one.lesson).sort())
    .toEqual(order.keys.slice(0, 2).sort());
});
