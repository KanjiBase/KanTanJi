import { expect, type APIRequestContext, type Page } from '@playwright/test';

/** What a test starts from, made through the API: accounts, a deck, classes. */

export type Account = { username: string; password: string; token: string; user: { id: string } };
export type Room = { id: string; name: string; join_code: string };

const KANJI = ['一', '二', '三', '四', '五'];

export class World {
  constructor(private readonly request: APIRequestContext) {}

  private async call<T>(method: string, path: string, account: Account | null, data?: unknown): Promise<T> {
    const response = await this.request.fetch(`/api/v1${path}`, {
      method,
      data,
      headers: account ? { Authorization: `Bearer ${account.token}` } : {},
    });
    expect(response.ok(), `${method} ${path}: ${response.status()} ${await response.text()}`).toBe(true);
    return (response.status() === 204 ? undefined : await response.json()) as T;
  }

  async account(role: 'student' | 'teacher'): Promise<Account> {
    const username = `e2e-${crypto.randomUUID().slice(0, 12)}`;
    const password = crypto.randomUUID();
    const made = await this.call<{ access_token: string; user: { id: string } }>('POST', '/auth/register', null, {
      username,
      password,
      display_name: username,
      role,
    });
    return { username, password, token: made.access_token, user: made.user };
  }

  /** A deck of the teacher's with lessons "Lesson 1" to "Lesson 5"; their keys by number. */
  async deck(teacher: Account, title = 'Numbers', kanjiMeanings = false): Promise<{ id: string; title: string; keys: string[] }> {
    const { deck } = await this.call<{ deck: { id: string } }>('POST', '/decks/import', teacher, {
      slug: 'numbers',
      title,
      entries: KANJI.map((kanji, index) => ({
        kanji,
        onyomi: [],
        kunyomi: [],
        lesson: `Lesson ${index + 1}`,
        ...(kanjiMeanings ? { meanings: { en: `number ${index + 1}`, cs: `číslo ${index + 1}` } } : {}),
        vocab: [
          { tango: `${kanji}<${'あいうえお'[index]}>`, imi: `first ${index + 1}` },
          { tango: `${kanji}日<${'かきくけこ'[index]}にち>`, imi: `second ${index + 1}` },
        ],
      })),
    });
    const { lessons } = await this.call<{ lessons: { key: string }[] }>('GET', `/decks/${deck.id}`, teacher);
    return { id: deck.id, title, keys: lessons.map((lesson) => lesson.key) };
  }

  async room(teacher: Account, name: string, students: Account[] = []): Promise<Room> {
    const room = await this.call<Room>('POST', '/classrooms', teacher, { name, description: '' });
    for (const student of students) {
      await this.call('POST', '/classrooms/join', student, { join_code: room.join_code });
    }
    return room;
  }

  /** Adds a unit to a class, opening in `openIn` seconds; `null` for one without a date. */
  async unit(
    teacher: Account,
    room: Room,
    title: string,
    items: Record<string, unknown>[],
    openIn: number | null = 0,
  ): Promise<string> {
    const { units } = await this.call<{ units: { id: string }[] }>('POST', `/classrooms/${room.id}/units`, teacher, {
      title,
      items,
      opening: openIn === null ? 'later' : openIn === 0 ? 'now' : 'at',
      opens_at: openIn ? new Date(Date.now() + openIn * 1000).toISOString() : null,
    });
    return units[units.length - 1].id;
  }

  /** Has the class study these lessons of one deck, in one open unit. */
  async studies(teacher: Account, room: Room, deckId: string, lessonKeys: string[] | null): Promise<void> {
    const step = lessons(deckId, lessonKeys);
    const path = `/classrooms/${room.id}`;
    const { units } = await this.call<{ units: { items: { id: string }[] }[] }>('GET', `${path}/curriculum`, teacher);
    if (units.length === 0) await this.unit(teacher, room, 'Now studying', [step]);
    else await this.call('PUT', `${path}/steps/${units[0].items[0].id}`, teacher, step);
  }

  /** The student answers this many words of the deck right, as a device syncs it. */
  async practise(student: Account, deckId: string, count: number): Promise<void> {
    const deck = await this.call<{ entries: { vocab: { id: string; reading: string }[] }[] }>('GET', `/decks/${deckId}`, student);
    const now = new Date().toISOString();
    await this.call('POST', '/sync', student, {
      operations: [
        {
          op_id: crypto.randomUUID(), kind: 'practice.finished', deck_id: deckId, mode: 'tango_to_reading',
          meaning_language: 'cs', started_at: now, completed_at: now,
          answers: deck.entries
            .flatMap((entry) => entry.vocab)
            .slice(0, count)
            .map((word) => ({ vocab_id: word.id, text: word.reading })),
        },
      ],
    });
  }

  /** The student misread the first words of the deck, so many times each. */
  async misread(student: Account, deckId: string, words: number, times: number): Promise<void> {
    const deck = await this.call<{ entries: { vocab: { id: string }[] }[] }>('GET', `/decks/${deckId}`, student);
    const now = new Date().toISOString();
    await this.call('POST', '/sync', student, {
      operations: Array.from({ length: times }, () => ({
        op_id: crypto.randomUUID(), kind: 'practice.finished', deck_id: deckId, mode: 'tango_to_reading',
        meaning_language: 'cs', started_at: now, completed_at: now,
        answers: deck.entries.flatMap((entry) => entry.vocab).slice(0, words).map((word) => ({ vocab_id: word.id, text: 'ぬぬぬ' })),
      })),
    });
  }

  /** The student rated this many cards of the deck, so many days ago. */
  async cards(student: Account, deckId: string, count: number, daysAgo: number): Promise<void> {
    const deck = await this.call<{ entries: { vocab: { id: string }[] }[] }>('GET', `/decks/${deckId}`, student);
    const when = new Date(Date.now() - daysAgo * 86_400_000).toISOString();
    const { results } = await this.call<{ results: { status: string; reason: string | null }[] }>('POST', '/sync', student, {
      operations: [
        {
          op_id: crypto.randomUUID(), kind: 'practice.finished', decks: [{ deck_id: deckId }],
          meaning_language: 'cs', started_at: when, completed_at: when,
          answers: deck.entries.flatMap((entry) => entry.vocab).slice(0, count)
            .map((word) => ({ deck_id: deckId, mode: 'card_meaning', item: `word:${word.id}`, rating: 'good' })),
        },
      ],
    });
    // Practice more than 30 days old is refused, and the test would start from nothing.
    expect(results).toMatchObject([{ status: 'applied' }]);
  }

  async preferences(account: Account): Promise<Record<string, { value: unknown }>> {
    const { preferences } = await this.call<{ preferences: { key: string; value: unknown }[] }>('GET', '/preferences', account);
    return Object.fromEntries(preferences.map((one) => [one.key, one]));
  }

  async schedule(student: Account): Promise<{ states: { item: string; skill: string }[] }> {
    return this.call('GET', '/schedule', student);
  }

  async decks(account: Account): Promise<{ id: string; title: string; is_owner: boolean; vocab_count: number }[]> {
    return (await this.call<{ decks: { id: string; title: string; is_owner: boolean; vocab_count: number }[] }>('GET', '/decks', account)).decks;
  }

  async deckDetail(account: Account, deckId: string): Promise<{
    lessons?: { key: string; name: string }[];
    entries: { lesson?: string | null; vocab: { surface: string; imi: string; labels?: string[]; lesson?: string | null }[] }[];
  }> {
    return this.call('GET', `/decks/${deckId}`, account);
  }

  async classroom(account: Account, room: Room): Promise<{ deck_ids: string[] }> {
    return this.call('GET', `/classrooms/${room.id}`, account);
  }

  async favourites(student: Account): Promise<{ item: string; starred: boolean }[]> {
    return (await this.call<{ favourites: { item: string; starred: boolean }[] }>('GET', '/favourites', student)).favourites;
  }

  async homework(teacher: Account, room: Room, deckId: string, title: string, unitId?: string): Promise<void> {
    await this.call('POST', '/assignments', teacher, {
      unit_id: unitId ?? null,
      classroom_ids: [room.id],
      title,
      kind: 'deck_practice',
      deck_id: deckId,
      mode: 'tango_to_imi',
      question_count: 4,
    });
  }
}

/** A step practising these lessons of a deck, or all of it. */
export const lessons = (deckId: string, keys: string[] | null) => ({
  kind: 'exercise',
  deck_id: deckId,
  settings: keys ? { lesson_keys: keys } : {},
});

/** Open the app already signed in, as somebody coming back to it. */
export async function openAs(page: Page, account: Account, hash = '#/home'): Promise<void> {
  await page.addInitScript(
    ([token, user]) => {
      if (!window.localStorage.getItem('@kantanji/session')) {
        window.localStorage.setItem('@kantanji/session', JSON.stringify({ token, user: JSON.parse(user) }));
      }
    },
    [account.token, JSON.stringify(account.user)],
  );
  await page.goto(`/${hash}`);
}

export async function signIn(page: Page, account: Account): Promise<void> {
  await page.goto('/#/login');
  await page.getByLabel('Username').fill(account.username);
  await page.getByLabel('Password').fill(account.password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).last().click();
}

/** Enter a class from the list of them, and come back to `hash`. */
export async function enter(page: Page, name: string, hash = '#/classes'): Promise<void> {
  const button = page.getByRole('button', { name: `Enter ${name}`, exact: true });
  // Custom practice may be open over the page.
  if (hash !== '#/classes') await page.keyboard.press('Escape');
  if (hash !== '#/classes') await page.getByRole('button', { name: /^(Change|Enter a class)$/ }).click();
  await button.click();
  await expectIn(page, name);
  if (hash !== '#/classes') await page.goto(`/${hash}`);
}

/** The Classes page is on this class. */
export async function expectIn(page: Page, name: string): Promise<void> {
  await expect(page.getByRole('button', { name: 'All classes', exact: true })).toBeVisible();
  await expect(page.getByText(name, { exact: true }).last()).toBeVisible();
}

/** A tab of the class entered. */
export const tab = (page: Page, name: string) => page.getByRole('tab', { name, exact: true });

/** What a learning page says it follows. */
export const studying = (page: Page, name: string) => page.getByText(`Studying in ${name}`, { exact: true });

type PracticeStep = 'Exercises' | 'Decks' | 'Only some words' | 'How many';

/** Custom practice, on the Practise page, at one of its steps: opened unless it is. */
export async function openCustom(page: Page, step: PracticeStep = 'Exercises'): Promise<void> {
  const steps = page.getByRole('tab', { name: step, exact: true });
  if (!(await steps.isVisible())) await page.getByRole('button', { name: 'Custom practice…', exact: true }).click();
  // Only a dialog that has faded in has the role, and only then does Escape close it.
  await expect(page.getByRole('dialog').filter({ has: steps })).toBeVisible();
  await steps.click();
}

export async function expectLessons(page: Page, chosen: number[]): Promise<void> {
  await openCustom(page, 'Decks');
  for (let lesson = 1; lesson <= 5; lesson += 1) {
    await expect(page.getByRole('checkbox', { name: `Lesson ${lesson}`, exact: true })).toBeChecked({
      checked: chosen.includes(lesson),
    });
  }
}

/** Resolves once a change of choice has reached the server. */
export const handedIn = (page: Page) =>
  page.waitForResponse(
    (response) =>
      response.url().endsWith('/api/v1/sync') &&
      (response.request().postData() ?? '').includes('preference.set') &&
      response.ok(),
  );
