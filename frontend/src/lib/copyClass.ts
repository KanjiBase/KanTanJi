import type { UnitOpening } from '../types';
import { badWhen, inputWhen, parseWhen } from './when';

/** The dates a copied class would have, as the server works them out. */
export type CopyPlan = {
  units: {
    id: string;
    title: string;
    old_opens_at: string | null;
    opening: UnitOpening;
    opens_at: string | null;
  }[];
  work: {
    kind: 'homework' | 'test' | 'step';
    id: string;
    title: string;
    unit_id: string | null;
    old_available_from: string | null;
    old_due_at: string | null;
    available_from: string | null;
    due_at: string | null;
    needs_deadline: boolean;
  }[];
};

/** The new dates as typed: a unit's opening, and for homework and tests from when and until when. */
export type CopyDates = Record<string, { from: string; due: string }>;

export function datesOf(plan: CopyPlan): CopyDates {
  return Object.fromEntries([
    ...plan.units.map((unit) => [unit.id, { from: inputWhen(unit.opens_at), due: '' }]),
    ...plan.work.map((item) => [item.id, { from: inputWhen(item.available_from), due: inputWhen(item.due_at) }]),
  ]);
}

/** A unit left without a date is open at once if it always was, else it waits for one. */
export function openingOf(unit: CopyPlan['units'][number], dates: CopyDates): UnitOpening {
  if (dates[unit.id].from.trim()) return 'at';
  return unit.opening === 'now' ? 'now' : 'later';
}

export type DateIssue = 'bad' | 'order' | 'deadline' | 'past' | 'sameDay';

/** The class cannot be created with these; the others are only worth a look. */
export const BLOCKING: ReadonlySet<DateIssue> = new Set<DateIssue>(['bad', 'order', 'deadline']);

/**
 * What is wrong or odd about the dates, by unit, homework or test.
 * `looseWait`: homework and tests outside any unit will wait in one without a date.
 */
export function dateIssues(
  plan: CopyPlan,
  dates: CopyDates,
  { looseWait, now }: { looseWait: boolean; now: number },
): Record<string, DateIssue> {
  const issues: Record<string, DateIssue> = {};
  const past = (typed: string) => {
    const when = parseWhen(typed);
    return when !== null && Date.parse(when) <= now;
  };
  const day = (typed: string) => {
    const when = parseWhen(typed);
    return when === null ? null : inputWhen(when).slice(0, 10);
  };

  const days = plan.units.map((unit) => day(dates[unit.id].from));
  plan.units.forEach((unit, index) => {
    const { from } = dates[unit.id];
    if (badWhen(from)) issues[unit.id] = 'bad';
    else if (past(from)) issues[unit.id] = 'past';
    else if (days[index] !== null && days.indexOf(days[index]) !== days.lastIndexOf(days[index])) {
      issues[unit.id] = 'sameDay';
    }
  });
  for (const item of plan.work) {
    const { from, due } = dates[item.id];
    const unit = plan.units.find((one) => one.id === item.unit_id);
    const waits = unit ? openingOf(unit, dates) === 'later' : looseWait;
    const opens = parseWhen(from);
    const closes = parseWhen(due);
    if (badWhen(from) || badWhen(due)) issues[item.id] = 'bad';
    else if (opens && closes && closes <= opens) issues[item.id] = 'order';
    else if (item.needs_deadline && !closes && !waits) issues[item.id] = 'deadline';
    else if (past(due)) issues[item.id] = 'past';
  }
  return issues;
}

/** The plan with the dates as typed, for the server. */
export function copyToSave(plan: CopyPlan, dates: CopyDates) {
  return {
    units: plan.units.map((unit) => ({
      id: unit.id,
      opening: openingOf(unit, dates),
      opens_at: parseWhen(dates[unit.id].from),
    })),
    work: plan.work.map((item) => ({
      id: item.id,
      available_from: parseWhen(dates[item.id].from),
      due_at: parseWhen(dates[item.id].due),
    })),
  };
}
