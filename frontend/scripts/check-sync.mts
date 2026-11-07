/**
 * Plays sessions with the device's quiz engine and hands them in to the real
 * server, checking that the server's re-grade agrees with what the device
 * showed.
 *
 * This is the check that matters most for offline-first practice: the learner
 * sees the device's score and bamboo straight away, and the server decides what
 * actually counts. If the two ports of the grading rules ever drift, a learner
 * would watch their bamboo change after a sync — this catches it first.
 *
 * Uses a throwaway account, so the demo users are untouched.
 *
 *   npm run check:sync                 # needs the stack running
 *   npm run check:sync -- http://host:3000
 */

import { buildOfflineSession, finishedOperation, gradeOffline } from '../src/offline/session.ts';
import { creditFor } from '../src/offline/kana.ts';
import type { DeckDetail } from '../src/types/index.ts';

const BASE = (process.argv[2] ?? 'http://localhost:3000').replace(/\/+$/, '');
const API = `${BASE}/api/v1`;

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

async function json<T>(path: string, init: RequestInit & { token?: string } = {}): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (init.token) headers.Authorization = `Bearer ${init.token}`;
  const response = await fetch(`${API}${path}`, { ...init, headers });
  if (!response.ok) throw new Error(`${init.method ?? 'GET'} ${path} -> ${response.status} ${await response.text()}`);
  return (await response.json()) as T;
}

function uuid(): string {
  return crypto.randomUUID();
}

/** Turns hiragana into katakana — the server must accept either. */
function katakana(text: string): string {
  return [...text].map((ch) => (ch >= 'ぁ' && ch <= 'ゖ' ? String.fromCharCode(ch.charCodeAt(0) + 0x60) : ch)).join('');
}

async function main(): Promise<void> {
  const name = `sync_check_${uuid().slice(0, 8)}`;
  const { access_token: token } = await json<{ access_token: string }>('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username: name, password: 'password123' }),
  });
  const { rules } = await json<{ rules: { bamboo_per_point: number } }>('/garden/shop', { token });
  const perPoint = rules.bamboo_per_point;

  const { decks } = await json<{ decks: { id: string }[] }>('/decks', { token });
  const deck = await json<DeckDetail>(`/decks/${encodeURIComponent(decks[0].id)}`, { token });
  const vocab = new Map(deck.entries.flatMap((entry) => entry.vocab).map((item) => [item.id, item]));
  console.log(`deck ${deck.id}, ${perPoint} bamboo per point\n`);

  let rounds = 0;
  for (const mode of ['tango_to_imi', 'tango_to_reading', 'imi_to_tango']) {
    console.log(`--- ${mode} ---`);
    for (let round = 0; round < 3; round += 1) {
      const session = buildOfflineSession(deck, mode, 12, 4, { bambooPerPoint: perPoint });
      let shownBamboo = 0;
      let shownScore = 0;

      session.questions.forEach((question, index) => {
        const item = vocab.get(question.prompt.vocab_id);
        if (!item) throw new Error('prompt without a word');
        // A spread of answers: right, wrong, and — when typing — one kana off,
        // in katakana, or left empty. Varies by round so the mix changes.
        const pick = (index + round) % 4;
        let result;
        if (mode !== 'tango_to_reading') {
          // Word -> meaning offers meanings; meaning -> word offers words.
          const shows = mode === 'imi_to_tango' ? item.surface : item.imi;
          const right = question.options.find((option) => option.text === shows);
          const wrong = question.options.find((option) => option.text !== shows);
          result = gradeOffline(session.id, question.id, {
            optionId: (pick === 0 || pick === 3 ? right : wrong ?? right)!.id,
          });
        } else {
          const text =
            pick === 0 ? item.reading : pick === 1 ? item.reading.slice(0, -1) : pick === 2 ? katakana(item.reading) : '';
          result = gradeOffline(session.id, question.id, { text });
        }
        shownBamboo += result.bamboo_awarded;
        shownScore += result.score;
      });

      const op = finishedOperation(session.id)!;
      const payload = Object.fromEntries(Object.entries(op).filter(([key]) => !key.startsWith('local_')));
      const response = await json<{ results: { status: string; score: number; bamboo_awarded: number; reason: string | null }[] }>(
        '/sync',
        {
          method: 'POST',
          token,
          body: JSON.stringify({
            operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
          }),
        },
      );
      const outcome = response.results[0];
      check(
        outcome.status === 'applied' && outcome.score === shownScore && outcome.bamboo_awarded === shownBamboo,
        `round ${round + 1}: device showed ${shownScore} pts / ${shownBamboo} bamboo, server gave ${outcome.score} / ${outcome.bamboo_awarded}${outcome.reason ? ` (${outcome.reason})` : ''}`,
      );
      rounds += 1;
    }
  }

  // A KanjiBase course, when the server has one: a session limited to one
  // lesson and to words readable at that point, with meanings asked in
  // English. The server must agree on the pool (a word outside it would be
  // rejected) and on the grading in that language.
  const course = (await json<{ decks: { id: string; lesson_count?: number }[] }>('/decks', { token })).decks.find(
    (item) => (item.lesson_count ?? 0) > 0,
  );
  if (course) {
    console.log('--- a KanjiBase course, one lesson, English meanings ---');
    const courseDeck = await json<DeckDetail>(`/decks/${encodeURIComponent(course.id)}`, { token });
    const firstLesson = courseDeck.lessons?.[0]?.key;
    const courseVocab = new Map(
      courseDeck.entries.flatMap((entry) => entry.vocab).map((item) => [item.id, item]),
    );
    for (const mode of ['tango_to_imi', 'tango_to_reading', 'imi_to_tango']) {
      const session = buildOfflineSession(courseDeck, mode, 8, 4, {
        bambooPerPoint: perPoint,
        lessonKeys: firstLesson ? [firstLesson] : null,
        maxLevel: 0,
        language: 'en',
      });
      let shownScore = 0;
      session.questions.forEach((question, index) => {
        const item = courseVocab.get(question.prompt.vocab_id)!;
        const result =
          mode !== 'tango_to_reading'
            ? gradeOffline(session.id, question.id, { optionId: question.options[index % question.options.length].id })
            : gradeOffline(session.id, question.id, { text: index % 2 ? item.reading : item.reading.slice(0, -1) });
        shownScore += result.score;
      });
      const op = finishedOperation(session.id)!;
      const payload = Object.fromEntries(Object.entries(op).filter(([key]) => !key.startsWith('local_')));
      const response = await json<{ results: { status: string; score: number; reason: string | null }[] }>('/sync', {
        method: 'POST',
        token,
        body: JSON.stringify({
          operations: [{ ...payload, op_id: uuid(), kind: 'practice.finished', created_at: new Date().toISOString() }],
        }),
      });
      const outcome = response.results[0];
      check(
        outcome.status === 'applied' && outcome.score === shownScore,
        `${mode}, lesson ${firstLesson}: device ${shownScore}, server ${outcome.score}${outcome.reason ? ` (${outcome.reason})` : ''}`,
      );
      rounds += 1;
    }
  }

  // The credit rule itself, from the same table both sides use.
  check(creditFor(0) === 1 && creditFor(1) === 0.5 && creditFor(2) === 0, 'credit rule: 1 / 0.5 / 0');

  if (failures > 0) {
    console.error(`\n${failures} failure(s)`);
    process.exit(1);
  }
  console.log(`\nOK — ${rounds} sessions graded identically on the device and on the server`);
}

main().catch((error) => {
  console.error(error instanceof Error ? error.stack : error);
  process.exit(1);
});
