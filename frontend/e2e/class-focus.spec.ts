import { expect, test } from '@playwright/test';

import { World, enter, expectIn, expectLessons, handedIn, openAs, openCustom, signIn, studying, tab } from './world';

test('practise starts on the lessons the class covers, on every device', async ({ page, request, browser }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const five = await world.room(teacher, 'Only five', [student]);
  const all = await world.room(teacher, 'One to five', [student]);
  await world.studies(teacher, five, deck.id, [deck.keys[4]]);
  await world.studies(teacher, all, deck.id, deck.keys);

  await openAs(page, student, '#/decks');
  await expect(page.getByText('All my study', { exact: true })).toBeVisible();

  await enter(page, 'One to five', '#/decks');
  await expectLessons(page, [1, 2, 3, 4, 5]);
  const sent = handedIn(page);
  await enter(page, 'Only five', '#/decks');
  await expectLessons(page, [5]);
  await sent;

  await page.reload();
  await expect(studying(page, 'Only five')).toBeVisible();
  await expectLessons(page, [5]);

  const elsewhere = await (await browser.newContext()).newPage();
  await openAs(elsewhere, student, '#/decks');
  await expect(studying(elsewhere, 'Only five')).toBeVisible();
  await expectLessons(elsewhere, [5]);
  await elsewhere.context().close();
});

test('a learner’s own lessons last until the teacher moves the class on', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, [deck.keys[4]]);

  await openAs(page, student, '#/decks');
  await enter(page, 'The class', '#/decks');
  await expect(studying(page, 'The class')).toBeVisible();
  await expectLessons(page, [5]);

  await page.getByRole('checkbox', { name: 'Lesson 2', exact: true }).click();
  await expectLessons(page, [2, 5]);
  await page.reload();
  await expectLessons(page, [2, 5]);

  await world.studies(teacher, room, deck.id, [deck.keys[3], deck.keys[4]]);
  await page.reload();
  await expectLessons(page, [4, 5]);
});

for (const role of ['student', 'teacher'] as const) {
  test(`a ${role} stays in the class they entered until they leave it`, async ({ context, page, request }) => {
    const world = new World(request);
    const [teacher, student] = [await world.account('teacher'), await world.account('student')];
    await world.room(teacher, 'One', [student]);
    await world.room(teacher, 'Two', [student]);
    const who = role === 'student' ? student : teacher;

    await openAs(page, who, '#/classes');
    await enter(page, 'Two');
    await page.goto('/#/home');
    await page.goto('/#/classes');
    await expectIn(page, 'Two');
    // Reloaded at once: the choice may not have reached the server yet.
    await page.reload();
    await expectIn(page, 'Two');
    await page.waitForLoadState('networkidle');
    await expectIn(page, 'Two');
    await page.close();

    const again = await context.newPage();
    await openAs(again, who, '#/classes');
    await expectIn(again, 'Two');

    // Looking at the others is not leaving; leaving is.
    await again.goto('/#/decks');
    await again.getByRole('button', { name: 'Change', exact: true }).click();
    await expect(again.getByRole('button', { name: 'Enter One' })).toBeVisible();
    await again.goto('/#/decks');
    await expect(studying(again, 'Two')).toBeVisible();
    await again.goto('/#/classes');
    await again.reload();
    await again.getByRole('button', { name: 'All classes', exact: true }).click();
    await again.reload();
    await expect(again.getByRole('button', { name: 'Enter Two' })).toBeVisible();
  });
}

test('joining a class turns to it', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  await world.room(teacher, 'Earlier one', [student]);
  const room = await world.room(teacher, 'Joined last');

  await openAs(page, student, '#/classes');
  await expect(page.getByRole('button', { name: 'Enter Earlier one' })).toBeVisible();
  await page.getByRole('button', { name: 'Join a class' }).click();
  await page.getByLabel('Join code').fill(room.join_code);
  await page.getByRole('button', { name: 'Join', exact: true }).click();
  await expectIn(page, 'Joined last');
});

test('an answer that comes late does not take back what came since', async ({ page, request }) => {
  const world = new World(request);
  const teacher = await world.account('teacher');
  // The lists asked for before the class is made, still without it, arrive after it.
  let before = true;
  let arrive = () => {};
  const made = new Promise<void>((resolve) => (arrive = resolve));
  await page.route('**/api/v1/classrooms', async (route) => {
    if (route.request().method() !== 'GET' || !before) {
      before = false;
      return route.continue();
    }
    const response = await route.fetch();
    await made;
    await route.fulfill({ response });
  });
  await openAs(page, teacher, '#/classes');
  await page.getByRole('button', { name: 'Create a class' }).first().click();
  await page.getByLabel('Class name').fill('Just made');
  await page.getByRole('radio', { name: 'Start empty', exact: true }).click();
  await page.getByRole('button', { name: 'Create a class' }).last().click();
  await expectIn(page, 'Just made');
  arrive();
  for (let look = 0; look < 30; look += 1) {
    expect(await page.getByRole('button', { name: 'All classes', exact: true }).count()).toBe(1);
    await page.waitForTimeout(50);
  }
});

test('an old link to homework opens the Classes page, which works offline', async ({ page, context, request }) => {
  // The app looks for a connection only every 15 seconds.
  test.slow();
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  const other = await world.room(teacher, 'The other', [student]);
  await world.studies(teacher, room, deck.id, null);
  await world.studies(teacher, other, deck.id, null);
  await world.homework(teacher, room, deck.id, 'Count to five');
  await world.homework(teacher, other, deck.id, 'Something else');

  await openAs(page, student, '#/homework');
  await expect(page).toHaveURL(/#\/classes$/);
  await expect(page.getByText('Count to five')).toBeVisible();
  await expect(page.getByText('Something else')).toBeVisible();
  // The sync's last requests: by then everything is on the device.
  await page.waitForLoadState('networkidle');

  await page.goto('/#/home');
  await context.setOffline(true);
  await page.goto('/#/classes');
  await enter(page, 'The class');
  await expect(page.getByText('Count to five')).toBeVisible();
  await expect(page.getByText('Something else')).toBeHidden();

  // Handed in once there is a connection again.
  const sent = handedIn(page);
  await context.setOffline(false);
  await sent;
});

test('a teacher plans what the class studies', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  await world.deck(teacher, 'Numbers to study');
  await world.room(teacher, 'The class', [student]);

  await openAs(page, teacher, '#/classes');
  await enter(page, 'The class');
  await page.getByRole('button', { name: 'Add a unit' }).click();
  await page.getByLabel('Unit title').fill('Week 1');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Add step: Week 1' }).click();
  await page.getByRole('button', { name: 'Exercise', exact: true }).click();
  await page.getByRole('button', { name: 'Words from' }).click();
  await page.getByRole('radio', { name: /Numbers to study/ }).click();
  await page.getByRole('radio', { name: 'By lesson' }).click();
  await page.getByRole('checkbox', { name: 'Lesson 5', exact: true }).click();

  // Not saved yet, so turning to another tab asks first.
  await tab(page, 'Students').click();
  await page.getByRole('button', { name: 'Keep editing' }).click();
  await page.getByRole('button', { name: 'Add step', exact: true }).click();
  await expect(page.getByText('Now', { exact: true })).toBeVisible();
  await expect(page.getByText('Lesson 5', { exact: true })).toBeVisible();

  await tab(page, 'Students').click();
  await expect(page.getByText(`@${student.username}`)).toBeVisible();
  await tab(page, 'Progress').click();
  await expect(page.getByText('No answers from this class in this period yet.')).toBeVisible();

  // Renamed in the settings, which ask before losing what is not saved.
  await tab(page, 'Settings').click();
  await page.getByLabel('Class name').fill('The renamed');
  await tab(page, 'Plan').click();
  await page.getByRole('button', { name: 'Keep editing' }).click();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'The renamed' })).toBeVisible();

  // On a phone the tabs scroll rather than widen the page.
  await page.setViewportSize({ width: 390, height: 800 });
  await tab(page, 'Plan').click();
  await expect(tab(page, 'Plan')).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('my progress remembers its filters for each class', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, [deck.keys[4]]);

  const asked = page.waitForRequest((sent) => sent.url().includes(`/stats/me?days=30&classroom_id=${room.id}`));
  await openAs(page, student, '#/stats');
  await enter(page, 'The class', '#/stats');
  await asked;
  await page.getByRole('radio', { name: '7 days' }).click();
  await page.getByRole('button', { name: 'Exit class', exact: true }).click();
  await expect(page.getByRole('radio', { name: '30 days' })).toBeChecked();
  await enter(page, 'The class', '#/stats');
  await expect(page.getByRole('radio', { name: '7 days' })).toBeChecked();
});

test('classes that arrive after signing out do not reach the next account', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, first, second] = [
    await world.account('teacher'),
    await world.account('student'),
    await world.account('student'),
  ];
  await world.room(teacher, 'Of the first', [first]);

  await page.addInitScript(() => {
    const writtenTo: string[] = [];
    (window as unknown as { writtenTo: string[] }).writtenTo = writtenTo;
    const put = IDBObjectStore.prototype.put;
    IDBObjectStore.prototype.put = function (value: unknown, key?: IDBValidKey) {
      if (JSON.stringify(value).includes('Of the first')) writtenTo.push(this.transaction.db.name);
      return key === undefined ? put.call(this, value) : put.call(this, value, key);
    };
  });

  // Answers about the first learner's classes are held back until they are gone.
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let holding = true;
  const late: Promise<void>[] = [];
  await page.route('**/api/v1/classrooms', async (route) => {
    if (!holding) return route.continue();
    const response = await route.fetch();
    const answered = held.then(() => route.fulfill({ response }));
    late.push(answered);
    return answered;
  });
  await signIn(page, first);
  await expect.poll(() => late.length).toBeGreaterThan(0);

  await page.getByRole('button', { name: /Sign out$/ }).click();
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByRole('button', { name: /Sign out$/ })).toBeHidden();
  holding = false;
  await signIn(page, second);
  await expect(page.getByRole('button', { name: `${second.username} · Sign out` })).toBeVisible();
  await page.goto('/#/classes');
  await expect(page.getByText('You are not in any class yet.')).toBeVisible();
  release();
  await Promise.all(late);

  // Every store the first learner's class was written to; a later answer of the
  // second's own would soon cover it up. Long enough for the write to happen.
  await page.waitForTimeout(2_000);
  expect(await page.evaluate(() => (window as unknown as { writtenTo: string[] }).writtenTo)).toEqual([]);
});

test('a teacher runs their own class and is a student in a colleague’s', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, colleague, student] = [
    await world.account('teacher'),
    await world.account('teacher'),
    await world.account('student'),
  ];
  const deck = await world.deck(colleague);
  const theirs = await world.room(colleague, 'Theirs', [student]);
  await world.studies(colleague, theirs, deck.id, [deck.keys[4]]);
  await world.homework(colleague, theirs, deck.id, 'Set for me');
  const ownDeck = await world.deck(teacher, 'My numbers');
  const mine = await world.room(teacher, 'Mine');
  await world.homework(teacher, mine, ownDeck.id, 'Set by me');

  await openAs(page, teacher, '#/classes');
  await page.getByRole('button', { name: 'Join a class' }).click();
  await page.getByLabel('Join code').fill(theirs.join_code);
  await page.getByRole('button', { name: 'Join', exact: true }).click();

  // In the colleague's class: something to start, nothing to run.
  await expectIn(page, 'Theirs');
  await expect(page.getByText('Set for me')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'New homework' })).toBeHidden();
  await expect(tab(page, 'Students')).toBeHidden();
  await expect(tab(page, 'Plan')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('button', { name: 'Add a unit' })).toBeHidden();

  await page.getByRole('button', { name: 'All classes', exact: true }).click();
  await enter(page, 'Mine');
  await expect(page.getByRole('button', { name: 'Add a unit' })).toBeVisible();
  await expect(tab(page, 'Students')).toBeVisible();

  await page.getByRole('button', { name: 'All classes', exact: true }).click();
  await expect(page.getByText('Set for me')).toBeVisible();
  await expect(page.getByText('Set by me')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start', exact: true })).toHaveCount(1);
  await expect(page.getByRole('button', { name: 'Edit', exact: true })).toHaveCount(1);
  await expect(page.getByText('Tests you wrote')).toBeVisible();
  await expect(page.getByText('Tests set for you')).toBeVisible();

  // Homework can be set only for a class they teach.
  await page.goto('/#/homeworkEditor');
  await page.getByRole('button', { name: 'Set for these classes' }).click();
  await expect(page.getByRole('checkbox', { name: /^Mine/ })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: /^Theirs/ })).toBeHidden();
});

test('a student lists an own deck under a class, for themselves alone', async ({ page, request }) => {
  const world = new World(request);
  const [teacher, student] = [await world.account('teacher'), await world.account('student')];
  const deck = await world.deck(teacher);
  const room = await world.room(teacher, 'The class', [student]);
  await world.studies(teacher, room, deck.id, deck.keys);
  await world.deck(student, 'My own words');
  await openAs(page, student, '#/classes');
  await enter(page, 'The class');

  await page.getByText('Choose a deck', { exact: true }).click();
  const kept = handedIn(page);
  await page.getByRole('radio', { name: 'My own words', exact: true }).click();
  await kept;
  await expect(page.getByRole('button', { name: 'Take My own words off this class' })).toBeVisible();

  // Offered where the class's decks are.
  await page.goto('/#/decks');
  await openCustom(page, 'Decks');
  await expect(page.getByRole('checkbox', { name: 'My own words', exact: true })).toBeVisible();
  // The class itself has only what its teacher gave it.
  expect((await world.classroom(teacher, room)).deck_ids).not.toContain((await world.decks(student)).find((one) => one.is_owner)?.id);
});
