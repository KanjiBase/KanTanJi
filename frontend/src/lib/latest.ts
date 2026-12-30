/**
 * For answers that can overtake each other. Each question takes a ticket when
 * it is asked; the ticket then says whether its answer still counts: not once
 * one asked later has been taken.
 */
export function latestOnly(): () => () => boolean {
  let asked = 0;
  let taken = 0;
  return () => {
    const mine = (asked += 1);
    return () => {
      if (mine < taken) return false;
      taken = mine;
      return true;
    };
  };
}
