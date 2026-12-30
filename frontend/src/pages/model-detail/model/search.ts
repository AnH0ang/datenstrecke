import type { Trial } from "@/shared/api";
import { language } from "@/shared/i18n";

export type Point = { x: number; y: number; params: Record<string, unknown> };

/** The best value up to each trial. */
export function bestSoFar(values: number[], minimize: boolean): number[] {
  let best = values[0] ?? 0;
  return values.map((value) => (best = minimize ? Math.min(best, value) : Math.max(best, value)));
}

/** The place of the best value. */
export const bestAt = (values: number[], minimize: boolean): number =>
  values.indexOf(minimize ? Math.min(...values) : Math.max(...values));

/** The parameters of some trials that were given as numbers, and the ones that were chosen from a list. */
export function paramsOf(trials: Trial[]): { name: string; numeric: boolean }[] {
  const names = [...new Set(trials.flatMap((trial) => Object.keys(trial.params)))];
  return names.map((name) => ({
    name,
    numeric: trials.every((trial) => !(name in trial.params) || typeof trial.params[name] === "number"),
  }));
}

/** Whether values are spread over several orders of magnitude, so that a logarithmic axis shows them better. */
export function isWide(values: number[]): boolean {
  const lowest = Math.min(...values);
  return lowest > 0 && Math.max(...values) / lowest >= 30;
}

/** A number in as few digits as it takes to tell it from its neighbours. */
export const short = (value: unknown): string =>
  typeof value === "number" && !Number.isInteger(value)
    ? value.toLocaleString(language, { maximumSignificantDigits: 3, useGrouping: false })
    : String(value);

/** Writes the ticks of an axis with as many digits as it takes to tell them apart. */
export function tickFormat(values: number[]): (value: number) => string {
  const step = (Math.max(...values) - Math.min(...values)) / 4;
  const digits = step > 0 ? Math.min(Math.max(Math.ceil(-Math.log10(step)), 0), 6) : 3;
  return (value) => value.toLocaleString(language, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** The powers of ten around some values, for a logarithmic axis. */
export function powersAround(values: number[]): number[] {
  const [first, last] = [
    Math.floor(Math.log10(Math.min(...values)) + 1e-9),
    Math.ceil(Math.log10(Math.max(...values)) - 1e-9),
  ];
  return Array.from({ length: last - first + 1 }, (_, index) => Number(`1e${first + index}`));
}
