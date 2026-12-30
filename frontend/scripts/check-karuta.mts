/**
 * Checks karuta (`src/lib/karuta.ts`): every call has exactly one right card
 * on the table, a wrong card changes nothing, and a finished round has taken
 * as many different cards as the server pays for (`backend/app/services/karuta.py`).
 *
 *   npm run check:karuta        # no server needed
 */

import { callsOf, playable, startRound, take, type KarutaCard } from '../src/lib/karuta.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

function seeded(seed: number): () => number {
  let value = seed;
  return () => {
    value = (value * 1103515245 + 12345) % 2147483648;
    return value / 2147483648;
  };
}

const card = (face: string, meaning: string, onyomi: string[] = [], kunyomi: string[] = [], level = 1): KarutaCard => ({
  id: `kanji:${face}`, face, meanings: meaning ? { en: meaning } : {}, onyomi, kunyomi, level,
});
const cards = [
  card('一', 'one', ['イチ']), card('二', 'two', ['ニ']), card('三', 'three', ['サン']),
  card('山', 'mountain', ['サン'], ['やま']), card('川', 'river', ['セン'], ['かわ']),
  card('日', 'day', ['ニチ']), card('月', 'month', ['ゲツ']), card('火', 'fire', ['カ']),
  card('水', 'water', ['スイ']), card('木', 'tree', ['モク']), card('金', 'gold', ['キン']),
  card('土', 'soil', ['ド']), card('〇', ''),
];

check(callsOf(card('〇', ''), 'en').length === 0, 'a card with nothing to call is left out');
check(
  playable([card('一', 'one', ['イチ']), card('二', 'two', ['ニ'], [], 0)], 'en').map((one) => one.face).join('') === '一',
  'a card whose kanji was never practised is not dealt: a call for it could only be guessed',
);
check(callsOf(cards[3], 'en').find((call) => call.kind === 'reading')?.text === 'サン・やま', 'readings are called together');

for (const seed of [1, 2, 3, 4, 5]) {
  const random = seeded(seed);
  let state = startRound(cards, { tableSize: 8, calls: 10, language: 'en', random });
  check(state.table.length === 8 && !state.table.includes('kanji:〇'), `seed ${seed}: eight playable cards on the table`);
  let unique = true;
  let wrongKept = true;
  while (state.call) {
    const call = state.call;
    const matching = state.table.filter((id) => {
      const one = cards.find((item) => item.id === id)!;
      return callsOf(one, 'en').some((other) => other.kind === call.kind && other.text === call.text);
    });
    unique &&= matching.length === 1 && matching[0] === call.cardId;
    const wrong = state.table.find((id) => id !== call.cardId)!;
    const missed = take(state, wrong, cards, { language: 'en', random });
    wrongKept &&= !missed.right && missed.state.call === call && missed.state.table === state.table && missed.state.missed;
    state = take(missed.state, call.cardId, cards, { language: 'en', random }).state;
  }
  check(unique, `seed ${seed}: every call has one right card`);
  check(wrongKept, `seed ${seed}: a wrong card keeps the call and the table`);
  check(state.taken.length === 10 && new Set(state.taken).size === 10, `seed ${seed}: ten different cards taken`);
  check(state.callsLeft === 0 && state.table.length === 2, `seed ${seed}: the table thins once the deck runs out`);
}

console.log(failures ? `\n${failures} failure(s)` : '\nall karuta checks passed');
process.exit(failures ? 1 : 0);
