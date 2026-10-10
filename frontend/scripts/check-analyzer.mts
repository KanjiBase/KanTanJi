/**
 * Cross-checks the offline Reader against the server's own analyser.
 *
 * The furigana engine exists twice — `backend/app/services/text_analyzer.py`
 * and `frontend/src/offline/analyzer.ts` — so that the Reader works from a
 * saved deck. This script fetches a real deck, runs the TypeScript port over
 * some text, asks the backend to analyse the same text, and compares.
 *
 *   npm run check:analyzer                 # needs the stack running
 *   npm run check:analyzer -- http://host:3000
 *
 * This is the highest-value check of the port: it compares against the real
 * implementation rather than against fixtures someone wrote by hand.
 */

import { analyzeOffline } from '../src/offline/analyzer.ts';
import type { AnalyzeResult, DeckDetail } from '../src/types/index.ts';

const BASE = (process.argv[2] ?? 'http://localhost:3000').replace(/\/+$/, '');
const API = `${BASE}/api/v1`;

const SAMPLES = [
  '山田先生は大学で日本文学を教えます。一年生の学生は先月から花見に行きました。',
  '私は日本語を勉強しています。一年生の学生です。',
  'ひらがなだけ',
  '田中さんは中学校の先生で、毎日forty分歩きます。',
];

async function main(): Promise<void> {
  const decksResponse = await fetch(`${API}/decks`);
  if (!decksResponse.ok) throw new Error(`GET /decks -> ${decksResponse.status}`);
  const { decks } = (await decksResponse.json()) as { decks: { id: string }[] };
  if (decks.length === 0) throw new Error('no decks in the database');

  const deckResponse = await fetch(`${API}/decks/${encodeURIComponent(decks[0].id)}`);
  const deck = (await deckResponse.json()) as DeckDetail;
  console.log(`deck ${deck.id}: ${deck.kanji_count} kanji, ${deck.vocab_count} words\n`);

  let failures = 0;

  for (const text of SAMPLES) {
    const serverResponse = await fetch(`${API}/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    const server = (await serverResponse.json()) as AnalyzeResult;
    const local = analyzeOffline(text, [deck]);

    const render = (result: AnalyzeResult) =>
      result.tokens
        .map((token) =>
          token.kind === 'text' ? token.surface : `${token.surface}[${token.reading ?? '?'}]`,
        )
        .join('');

    const serverRendered = render(server);
    const localRendered = render(local);
    const counts =
      server.total_kanji === local.total_kanji &&
      server.distinct_kanji === local.distinct_kanji &&
      server.matched_words === local.matched_words &&
      server.unknown_kanji === local.unknown_kanji;
    const lossless = local.tokens.map((token) => token.surface).join('') === text;
    const ok = serverRendered === localRendered && counts && lossless;

    if (!ok) failures += 1;
    console.log(`${ok ? 'ok  ' : 'FAIL'}  ${text}`);
    console.log(`      server: ${serverRendered}`);
    if (!ok) {
      console.log(`      local : ${localRendered}`);
      console.log(
        `      counts server=${server.total_kanji}/${server.distinct_kanji}/` +
          `${server.matched_words}/${server.unknown_kanji} ` +
          `local=${local.total_kanji}/${local.distinct_kanji}/` +
          `${local.matched_words}/${local.unknown_kanji}  lossless=${lossless}`,
      );
    }
  }

  if (failures > 0) {
    console.error(`\n${failures} sample(s) differ from the server`);
    process.exit(1);
  }
  console.log('\nOK — the offline analyser matches the server');
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
