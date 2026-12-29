/** Finds out that a column has another name now, by comparing two checks. */
type Schemas = Record<string, Record<string, string>>;
export type ColumnRename = { dataset: string; from: string; to: string };

/** At most this many columns at once. More of them are another table, not other names. */
const MOST = 5;

/**
 * Datasets that lost some columns and got as many others of the same types, in the same order. `order` lists the
 * datasets from the sources on: what comes after a renamed column has the new name for the same reason, so only
 * the first one counts. A type that is not known fits any other.
 */
export function renamesFind(before: Schemas, after: Schemas, order: string[]): ColumnRename[] {
  const found: ColumnRename[] = [];
  for (const dataset of order) {
    const [old, now] = [before[dataset], after[dataset]];
    if (!old || !now) continue;
    const lost = Object.entries(old).filter(([name]) => !(name in now));
    const come = Object.entries(now).filter(([name]) => !(name in old));
    if (!lost.length || lost.length !== come.length || lost.length > MOST) continue;
    lost.forEach(([from, type], index) => {
      const [to, other] = come[index]!;
      const known = found.some((item) => item.from === from && item.to === to);
      if (!known && (type === other || !type || !other)) found.push({ dataset, from, to });
    });
  }
  return found;
}

/** Adds what was found to what is still open. A second new name for a column replaces the first. */
export function renamesMerge<T extends ColumnRename>(open: T[], found: T[]): T[] {
  const result = [...open];
  for (const item of found) {
    const at = result.findIndex((other) => other.dataset === item.dataset && other.to === item.from);
    if (at < 0) result.push(item);
    else if (result[at]!.from === item.to) result.splice(at, 1);
    else result[at] = { ...result[at]!, to: item.to };
  }
  return result;
}
