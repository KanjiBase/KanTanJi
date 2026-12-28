/**
 * Checks what practice pays on the device against the server's rules.
 *
 * Right answers in a row multiply the bamboo, mistakes cost more for several
 * in a row. The device shows it answer by answer (`offline/payout.ts`) and the
 * server pays it when the session syncs (`app/services/practice_payout.py`), so
 * both are held to `data/practice-payout-fixtures.json` (`backend/smoke_test.py`
 * checks the server side). Also: the device's default rules are the fixtures'.
 *
 *   npm run check:payout        # no server needed
 */

import { readFileSync } from 'node:fs';

import { cardsCompleteDay, DEFAULT_RULES } from '../src/offline/garden.ts';
import { cardsPayout, gamePayout, payoutRules, sessionPayout, step, type PayoutRules } from '../src/offline/payout.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

type RawRules = {
  per_point: number;
  combo_tiers: [number, number][];
  miss_penalty: number;
  miss_penalty_step: number;
  miss_penalty_max: number;
};
type Case = {
  name: string;
  rules?: Partial<RawRules>;
  credits: number[];
  amounts: number[];
  combos: number[];
  broken: boolean[];
  net: number;
  best_combo: number;
  lost: number;
};
const fixtures = JSON.parse(
  readFileSync(new URL('../../data/practice-payout-fixtures.json', import.meta.url), 'utf8'),
) as {
  rules: RawRules;
  cases: Case[];
  card_rules: { card_bamboo: number; cards_paid_per_day: number; enough_for_the_day: number };
  cards: { name: string; before: number; count: number; pays: number; completes_day: boolean }[];
  game_rules: { flat: number; per_day: number };
  games: { name: string; answers: [number, boolean][]; before: number; pays: number; capped: boolean }[];
};

const toRules = (raw: RawRules): PayoutRules => ({
  perPoint: raw.per_point,
  comboTiers: raw.combo_tiers.map(([at, multiplier]) => ({ at, multiplier })),
  missPenalty: raw.miss_penalty,
  missPenaltyStep: raw.miss_penalty_step,
  missPenaltyMax: raw.miss_penalty_max,
});
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

console.log('shared fixtures');
for (const testCase of fixtures.cases) {
  const rules = toRules({ ...fixtures.rules, ...testCase.rules });
  const state = { combo: 0, misses: 0 };
  const steps = testCase.credits.map((credit) => step(state, credit, rules));
  const whole = sessionPayout(testCase.credits, rules);
  const ok =
    same(steps.map((s) => s.amount), testCase.amounts) &&
    same(steps.map((s) => s.combo), testCase.combos) &&
    same(steps.map((s) => s.comboBroken), testCase.broken) &&
    same(whole.perAnswer, testCase.amounts) &&
    whole.net === testCase.net &&
    whole.bestCombo === testCase.best_combo &&
    whole.lostToMistakes === testCase.lost;
  check(
    ok,
    `${testCase.name}${ok ? '' : ` — got ${JSON.stringify({ amounts: steps.map((s) => s.amount), combos: steps.map((s) => s.combo), broken: steps.map((s) => s.comboBroken), net: whole.net, best: whole.bestCombo, lost: whole.lostToMistakes })}`}`,
  );
}

console.log('flash cards');
const cardRules = { ...DEFAULT_RULES, ...fixtures.card_rules, streak_min_questions: fixtures.card_rules.enough_for_the_day };
for (const { name, before, count, pays, completes_day: completes } of fixtures.cards) {
  const paid = cardsPayout(before, count, cardRules);
  check(paid === pays && cardsCompleteDay(before, count, cardRules) === completes, `${name}: ${paid}`);
}
check(
  DEFAULT_RULES.card_bamboo === fixtures.card_rules.card_bamboo &&
    DEFAULT_RULES.cards_paid_per_day === fixtures.card_rules.cards_paid_per_day,
  'the device pays them like the server',
);

console.log('games');
for (const { name, answers, before, pays, capped } of fixtures.games) {
  const got = gamePayout(answers, toRules(fixtures.rules), {
    flat: fixtures.game_rules.flat,
    before,
    perDay: fixtures.game_rules.per_day,
  });
  check(got.paid === pays && got.capped === capped, `${name}: ${got.paid}${got.capped ? ' (capped)' : ''}`);
}

console.log('the device\'s defaults');
check(
  same(payoutRules(DEFAULT_RULES), toRules(fixtures.rules)),
  'DEFAULT_RULES pay what the fixtures (and the server\'s settings) pay',
);
check(payoutRules(DEFAULT_RULES, 0).perPoint === 0, 'a guest gets nothing per point');
// Rules cached before the combo existed: no tiers, no penalty — the flat rule.
const old = { ...DEFAULT_RULES } as Record<string, unknown>;
delete old.combo_tiers;
delete old.miss_penalty;
delete old.miss_penalty_step;
delete old.miss_penalty_max;
const flat = sessionPayout([1, 1, 1, 0], payoutRules(old as unknown as typeof DEFAULT_RULES));
check(flat.net === 30 && flat.lostToMistakes === 0, `rules without the new fields pay flat (${flat.net})`);

console.log(failures ? `\n${failures} failure(s)` : '\nall payout checks passed');
process.exit(failures ? 1 : 0);
