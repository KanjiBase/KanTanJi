import type { AnkiPreview, AnkiResult, choicesOf } from '../lib/ankiImport';
import type { ChosenFile } from '../lib/filePicker';
import { apiRequest } from './client';

type Choices = ReturnType<typeof choicesOf>;

function form(files: ChosenFile[], choices: Choices): FormData {
  const body = new FormData();
  for (const { name, file } of files) body.append('files', file, name);
  body.append('choices', JSON.stringify(choices));
  return body;
}

/** What the exports hold and how much of it is recognised. Nothing is kept. */
export const previewAnki = (files: ChosenFile[], choices: Choices, signal?: AbortSignal) =>
  apiRequest<AnkiPreview>('/decks/import/anki/preview', { method: 'POST', body: form(files, choices), signal });

export const importAnki = (files: ChosenFile[], choices: Choices) =>
  apiRequest<AnkiResult>('/decks/import/anki', { method: 'POST', body: form(files, choices) });
