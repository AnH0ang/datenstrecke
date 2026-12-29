/** The step list as plain values: every change returns a new list, which the page then writes to the YAML. */
import type { Value } from "@/entities/flow";

export type Fields = { enabled?: false; comment?: string; color?: string; group?: string };

/** A step on its own, or the steps in a row that share a group. */
export type Run = { group: string; start: number; end: number };

const groupOf = (op: Value | undefined) => (typeof op?.group === "string" ? op.group : "");

export function runsOf(ops: Value[]): Run[] {
  const runs: Run[] = [];
  for (const [index, op] of ops.entries()) {
    const last = runs.at(-1);
    if (last?.group && last.group === groupOf(op)) last.end = index;
    else runs.push({ group: groupOf(op), start: index, end: index });
  }
  return runs;
}

/** Sets fields of some steps, or removes them with undefined. */
export const stepsSet = (ops: Value[], picked: number[], fields: { [K in keyof Fields]: Fields[K] | undefined }) =>
  ops.map((op, index) =>
    picked.includes(index)
      ? Object.fromEntries(Object.entries({ ...op, ...fields }).filter(([, value]) => value !== undefined))
      : op,
  );

/**
 * The groups after steps came to a new place. Between two steps of a group they join it, and away from the rest of
 * their own group they leave it.
 */
export function stepsSettle(ops: Value[], start: number, count: number): Value[] {
  const [above, below] = [groupOf(ops[start - 1]), groupOf(ops[start + count])];
  const elsewhere = new Set(ops.filter((_, index) => index < start || index >= start + count).map(groupOf));
  return ops.map((op, index) => {
    if (index < start || index >= start + count) return op;
    const group = groupOf(op);
    if (above && above === below) return group === above ? op : { ...op, group: above };
    if (!group || group === above || group === below || !elsewhere.has(group)) return op;
    const { group: _, ...rest } = op;
    return rest;
  });
}

/** New steps in front of the step `at`. */
export const stepsInsert = (ops: Value[], at: number, added: Value[]) =>
  stepsSettle([...ops.slice(0, at), ...added, ...ops.slice(at)], at, added.length);

/** Moves steps to where the step `to` is, as when they are dropped on it. Returns the list and where they start. */
export function stepsMove(ops: Value[], picked: number[], from: number, to: number): { ops: Value[]; start: number } {
  const rest = [...ops.keys()].filter((index) => !picked.includes(index));
  const start = rest.filter((index) => (to > from ? index <= to : index < to)).length;
  const order = [...rest.slice(0, start), ...picked, ...rest.slice(start)];
  return { ops: order.map((index) => ops[index] as Value), start };
}

/**
 * Names for the steps of a list that stay with a step when it moves or changes. The YAML gives steps no names, so the
 * same text is the same step, and what is left over changed in its place.
 */
export function idsFollow(before: { ops: Value[]; ids: number[] }, ops: Value[]): number[] {
  const texts = before.ops.map((op) => JSON.stringify(op));
  const free = new Set(texts.keys());
  const same = ops.map((op) => {
    const text = JSON.stringify(op);
    const found = [...free].find((index) => texts[index] === text);
    if (found !== undefined) free.delete(found);
    return found;
  });
  const left = [...free];
  let last = Math.max(0, ...before.ids);
  return same.map((found) => before.ids[found ?? left.shift() ?? -1] ?? (last += 1));
}
