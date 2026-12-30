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

/** A file's content; the app's type definitions do not know Node's. */
const bytes = (text: string) => (globalThis as any).Buffer.from(text);

test('a teacher uploads a handout and a student opens it, reads a text and marks it offline', async ({ page, request, context, browser }) => {
  test.slow();
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const room = await world.room(teacher, 'The class', [student]);
  await world.unit(teacher, room, 'Week 1', [
    { kind: 'reading', title: 'Tale', settings: { text: '昔々、山に花が咲いた。', mark: true } },
  ]);
  const pdf = { name: 'numbers.pdf', mimeType: 'application/pdf', buffer: bytes('%PDF-1.4 numbers') };

  const theirs = await (await browser.newContext()).newPage();
  await openAs(theirs, teacher, '#/classes');
  await enter(theirs, 'The class');
  await theirs.getByRole('button', { name: 'Add step: Week 1' }).click();
  await theirs.getByRole('button', { name: 'Handout', exact: true }).click();
  const choosing = theirs.waitForEvent('filechooser');
  await theirs.getByRole('button', { name: 'Upload a file' }).click();
  await (await choosing).setFiles(pdf);
  await expect(theirs.getByRole('button', { name: 'Handout', exact: true })).toContainText('numbers.pdf');
  await theirs.getByRole('button', { name: 'Add step', exact: true }).click();
  await expect(theirs.getByRole('button', { name: 'Edit: numbers.pdf' })).toBeVisible();
  await tab(theirs, 'Handouts').click();
  await expect(theirs.getByText(/· Week 1$/)).toBeVisible();
  await theirs.getByRole('button', { name: 'Rename: numbers.pdf' }).click();
  await theirs.getByLabel('File name').fill('Numbers to print');
  await theirs.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(theirs.getByText('Numbers to print.pdf')).toBeVisible();
  // What is not a handout is refused, whatever it calls itself.
  const again = theirs.waitForEvent('filechooser');
  await theirs.getByRole('button', { name: 'Upload a file' }).click();
  await (await again).setFiles({ ...pdf, buffer: bytes('<svg onload="alert(1)"/>') });
  await expect(theirs.getByText('That type of file cannot be used', { exact: false })).toBeVisible();
  await theirs.context().close();

  await openAs(page, student, '#/classes');
  await enter(page, 'The class');
  const opened = context.waitForEvent('page');
  const served = context.waitForEvent('response', (response) => response.url().includes('/content?token='));
  await page.getByRole('button', { name: 'Open: Numbers to print.pdf' }).click();
  expect((await served).status()).toBe(200);
  expect((await served).headers()['content-type']).toBe('application/pdf');
  await (await opened).close();

  await page.getByRole('button', { name: 'Read: Tale' }).click();
  await expect(page.getByText('Tale', { exact: true })).toBeVisible();
  await expect(page.getByText('Kanji in this text')).toBeVisible();
  await page.goBack();

  await page.waitForLoadState('networkidle');
  await context.setOffline(true);
  await page.getByRole('button', { name: 'Mark as done: Tale' }).click();
  await expect(page.getByRole('button', { name: 'Not done yet: Tale' })).toBeVisible();
  const sent = page.waitForResponse((response) => (response.request().postData() ?? '').includes('step.marked'));
  await context.setOffline(false);
  expect((await sent).ok()).toBe(true);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Not done yet: Tale' })).toBeVisible();
});
