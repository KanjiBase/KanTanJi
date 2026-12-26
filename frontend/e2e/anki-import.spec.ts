import { expect, test, type Page } from '@playwright/test';

import { World, openAs } from './world';

/**
 * The page, with the server's answers made up: what is recognised in an export
 * is tested with real ones in `backend/tests/kantanji/test_anki_*.py`.
 */

const counts = { recognised: 0, unsure: 0, own: 0, incomplete: 0, phrases: 0, blank: 0, other: 0 };
const person = {
  kb_entity_id: '11111111-1111-4111-8111-111111111111', tango: '人<ひと>', surface: '人', reading: 'ひと',
  segments: [{ text: '人', ruby: 'ひと' }], meanings: { en: 'person' }, labels: [], exact: false,
};
const preview = {
  decks: [
    { name: 'KanTanJi::Elementary 2', notes: 3, reviews: 40, all_reviews: 40, counts: { ...counts, recognised: 3 }, suggested: 'kanjibase', kanjibase: [{ deck_id: 'kb-order', lesson: 'L2', words: 3, of: 4, suggested: true }], extra: 0, note_types: ['1'] },
    { name: 'Genki', notes: 4, reviews: 5, all_reviews: 9, counts: { ...counts, recognised: 1, unsure: 1, own: 1, blank: 1 }, suggested: 'deck', kanjibase: [], extra: 3, note_types: ['2'] },
    { name: 'Geography', notes: 1, reviews: 0, all_reviews: 7, counts: { ...counts, other: 1 }, suggested: 'skip', kanjibase: [], extra: 0, note_types: ['3'] },
  ],
  unsure: [{ note: 'g1', deck: 'Genki', surface: '人', reading: 'じん', meaning: '~ people', candidates: [person] }],
  note_types: [
    { id: '2', name: 'Japanese', fields: { Expression: '人', Meaning: '~ people' }, chosen: { word: 'Expression', reading: null, meaning: 'Meaning' } },
  ],
  has_reviews: true,
};

/** The choices sent along with the file. */
const sent = (body: string | null) => JSON.parse(/name="choices"\r\n\r\n(.*)\r\n/.exec(body ?? '')![1]);

async function chooseFile(page: Page, name: string): Promise<void> {
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: /^(Choose the file|Add another file)$/ }).click();
  await (await chooser).setFiles({ name, mimeType: 'application/octet-stream', buffer: (globalThis as any).Buffer.from('export') });
}

test('decks and progress are taken over from an Anki export, deck by deck', async ({ page, request }) => {
  const world = new World(request);
  const student = await world.account('student');
  await page.route('**/decks/import/anki/preview', (route) => route.fulfill({ json: preview }));
  await page.route('**/decks/import/anki', (route) => route.fulfill({ json: { decks: ['Genki I'], reviews: 45, items: 5 } }));
  await openAs(page, student, '#/myDecks');
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await page.getByRole('button', { name: 'Bring decks from Anki', exact: true }).click();

  await chooseFile(page, 'collection.colpkg');
  const [pack, genki, other] = preview.decks.map((deck) => page.getByTestId(`anki-${deck.name}`));
  await expect(pack.getByRole('radio', { name: "Use KanjiBase's deck" })).toBeChecked();
  await expect(genki.getByRole('radio', { name: "Use KanjiBase's deck" })).toHaveCount(0);
  await expect(genki).toContainText('recognised: 1 · to decide: 1 · only yours: 1 · blank: 1');
  await expect(genki.getByRole('radio', { name: 'Progress and a deck' })).toBeChecked();
  // Nothing of it could be practised, so there is nothing to take.
  await expect(other.getByRole('radio')).toHaveCount(1);

  await genki.getByLabel('Deck name').or(genki.getByRole('textbox')).first().fill('Genki I');
  await genki.getByRole('radio', { name: 'Czech', exact: true }).click();
  await page.getByTestId('unsure-人').getByRole('radio', { name: '人 (ひと): person' }).click();
  const importing = page.waitForRequest((one) => one.url().endsWith('/decks/import/anki'));
  await page.getByRole('button', { name: 'Take over', exact: true }).click();
  expect(sent((await importing).postData())).toEqual({
    decks: {
      'KanTanJi::Elementary 2': { action: 'kanjibase' },
      Genki: { action: 'deck', title: 'Genki I', language: 'cs' },
      Geography: { action: 'skip' },
    },
    words: { g1: person.kb_entity_id },
    fields: {},
    language: 'en',
  });
  await expect(page.getByText('New reviews: 45, about 5 words and kanji.')).toBeVisible();
  await expect(page.getByText('New decks: Genki I.')).toBeVisible();
  // KanjiBase's deck is what is learned from here on, on every device.
  await expect
    .poll(async () => (await world.preferences(student)).activeDecks?.value)
    .toEqual({ decks: [{ deck_id: 'kb-order', lesson: 'L2' }] });
});

test('a wrong field can be corrected, and a file that is no export is refused', async ({ page, request }) => {
  const student = await new World(request).account('student');
  await openAs(page, student, '#/ankiImport');
  // The real server says so.
  await chooseFile(page, 'holiday.apkg');
  await expect(page.getByText(/not an Anki export/)).toBeVisible();
  await page.getByRole('button', { name: 'Start over' }).click();

  await page.route('**/decks/import/anki/preview', (route) => route.fulfill({ json: preview }));
  await chooseFile(page, 'genki.apkg');
  await page.getByRole('button', { name: 'Show', exact: true }).click();
  const again = page.waitForRequest((one) => one.url().endsWith('/preview'));
  await page.getByRole('radio', { name: 'none' }).last().click();
  expect(sent((await again).postData()).fields).toEqual({ 2: { word: 'Expression', reading: null, meaning: null } });
  // A deck left out has nothing to decide.
  await page.getByTestId('anki-Genki').getByRole('radio', { name: 'Leave out' }).click();
  await expect(page.getByTestId('unsure-人')).toHaveCount(0);
});
