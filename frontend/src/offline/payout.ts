import type { ComboTier, GardenRules } from '../types';

/**
 * What practice pays: a combo of right answers multiplies the bamboo, and every
 * mistake costs some — more for several in a row.
 *
 * A port of the server's `app/services/practice_payout.py`: the device shows the
 * bamboo as each answer is given, the server pays the same when the session
 * syncs. Both are held to `data/practice-payout-fixtures.json`
 * (`npm run check:payout`).
 *
 * - **Right** (full credit): the combo grows and the answer pays a point at the
 *   combo's multiplier.
 * - **Near miss** (half credit): half a point at the current multiplier; the
 *   combo neither grows nor breaks.
 * - **Wrong**: the combo is gone, and `miss_penalty` is taken, plus
 *   `miss_penalty_step` for each further wrong answer in a row, up to
 *   `miss_penalty_max`.
 *
 * Mistakes are paid for out of what the session earns, never out of the
 * wallet: a session that comes to less than nothing pays nothing (`settle`).
 * With nothing paid per point (a guest) nothing is taken either.
 */

export type PayoutRules = {
  perPoint: number;
  comboTiers: ComboTier[];
  missPenalty: number;
  missPenaltyStep: number;
  missPenaltyMax: number;
};

export type PayoutState = { combo: number; misses: number };

export type PayoutStep = {
  /** Bamboo for this answer; negative for a mistake. */
  amount: number;
  /** What it was paid at (1 for a mistake). */
  multiplier: number;
  /** Right answers in a row after it. */
  combo: number;
  /** It ended a combo that had reached the first tier. */
  comboBroken: boolean;
};

/** What a session's answers come to. */
export type SessionTotals = {
  /** What the session pays: never below zero. */
  net: number;
  /** What mistakes actually took from the session's earnings, as a positive number. */
  lostToMistakes: number;
};

export type SessionPayout = SessionTotals & {
  /** What each answer counts for, mistakes negative. */
  perAnswer: number[];
  bestCombo: number;
};

const FULL_CREDIT = 1;

/** The payout part of the garden's rules; `perPoint` 0 for a guest. */
export function payoutRules(rules: GardenRules, perPoint = rules.bamboo_per_point): PayoutRules {
  return {
    perPoint,
    comboTiers: rules.combo_tiers ?? [],
    missPenalty: rules.miss_penalty ?? 0,
    missPenaltyStep: rules.miss_penalty_step ?? 0,
    missPenaltyMax: rules.miss_penalty_max ?? 0,
  };
}

/** The multiplier of the highest tier the combo has reached, or 1. */
export function multiplierFor(combo: number, rules: PayoutRules): number {
  let bestAt = 0;
  let best = 1;
  for (const tier of rules.comboTiers) {
    if (tier.at <= combo && tier.at >= bestAt) {
      bestAt = tier.at;
      best = tier.multiplier;
    }
  }
  return best;
}

function firstTier(rules: PayoutRules): number {
  return rules.comboTiers.length > 0 ? Math.min(...rules.comboTiers.map((tier) => tier.at)) : 0;
}

/** Pay one answer and move `state` on (in place). */
export function step(state: PayoutState, credit: number, rules: PayoutRules): PayoutStep {
  if (rules.perPoint <= 0) {
    return { amount: 0, multiplier: 1, combo: state.combo, comboBroken: false };
  }
  if (credit >= FULL_CREDIT) {
    state.combo += 1;
    state.misses = 0;
    const multiplier = multiplierFor(state.combo, rules);
    // The same small allowance as the server, so 10 × 1.5 floors to 15 on both.
    return { amount: Math.floor(rules.perPoint * multiplier + 1e-9), multiplier, combo: state.combo, comboBroken: false };
  }
  if (credit > 0) {
    state.misses = 0;
    const multiplier = multiplierFor(state.combo, rules);
    return {
      amount: Math.floor(credit * rules.perPoint * multiplier + 1e-9),
      multiplier,
      combo: state.combo,
      comboBroken: false,
    };
  }
  const penalty = Math.max(
    0,
    Math.min(rules.missPenalty + rules.missPenaltyStep * state.misses, rules.missPenaltyMax),
  );
  const first = firstTier(rules);
  const broken = first > 0 && state.combo >= first;
  state.misses += 1;
  state.combo = 0;
  // `0 - 0` rather than `-0`, so no penalty compares equal to nothing paid.
  return { amount: penalty === 0 ? 0 : -penalty, multiplier: 1, combo: 0, comboBroken: broken };
}

/**
 * What a session's answers come to (the server's `settle`). Penalties count
 * against what the session earns, so a later right answer pays back an earlier
 * mistake; a bad session ends at zero instead of below — it earns nothing but
 * takes nothing already in the wallet.
 */
export function settle(amounts: number[]): SessionTotals {
  let sum = 0;
  let earned = 0;
  for (const amount of amounts) {
    sum += amount;
    if (amount > 0) earned += amount;
  }
  const net = Math.max(0, sum);
  return { net, lostToMistakes: earned - net };
}

/**
 * What `count` flash cards pay after `before` others on the same day: the same
 * for every rating, for only so many a day. Mirrors `cards_payout`.
 */
export function cardsPayout(before: number, count: number, rules: GardenRules): number {
  const paid = (cards: number) => Math.min(cards, rules.cards_paid_per_day);
  return rules.card_bamboo * (paid(before + count) - paid(before));
}

/** Every answer of a session, in the order given. */
export function sessionPayout(credits: number[], rules: PayoutRules): SessionPayout {
  const state: PayoutState = { combo: 0, misses: 0 };
  const perAnswer: number[] = [];
  let bestCombo = 0;
  for (const credit of credits) {
    const paid = step(state, credit, rules);
    perAnswer.push(paid.amount);
    bestCombo = Math.max(bestCombo, paid.combo);
  }
  return { perAnswer, bestCombo, ...settle(perAnswer) };
}

/**
 * What a game session pays, and whether the day's limit cut it. `answers` are
 * `[counts, flat]` in the order given (`exercises/shared/evidence.ts`): flat
 * ones pay `flat` each and stay out of the combo, the rest pay as practice
 * does, all within `perDay` after `before` paid by games earlier that day.
 * The server's `game_payout`; both are held to the same fixtures.
 */
export function gamePayout(
  answers: readonly (readonly [number, boolean])[],
  rules: PayoutRules,
  { flat, before, perDay }: { flat: number; before: number; perDay: number },
): { paid: number; capped: boolean } {
  const earned =
    sessionPayout(answers.filter(([, isFlat]) => !isFlat).map(([counts]) => counts), rules).net +
    flat * answers.filter(([, isFlat]) => isFlat).length;
  const paid = Math.min(earned, Math.max(0, perDay - before));
  return { paid, capped: paid < earned };
}
