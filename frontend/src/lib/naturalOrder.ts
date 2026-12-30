/** By name with the numbers in it as numbers: 2 (81-160) before 2 (161-240). */
export function byName(a: string, b: string): number {
  const parts = (text: string) => text.toLocaleLowerCase().match(/\d+|\D+/g) ?? [];
  const [one, other] = [parts(a), parts(b)];
  for (let index = 0; index < Math.min(one.length, other.length); index += 1) {
    const numbers = [one[index], other[index]].map(Number);
    const order = numbers.some(Number.isNaN) ? one[index].localeCompare(other[index]) : numbers[0] - numbers[1];
    if (order) return order;
  }
  return one.length - other.length;
}
