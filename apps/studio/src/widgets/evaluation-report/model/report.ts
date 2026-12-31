import { language } from "@/shared/i18n";

/** What the engine records about an evaluation. The server passes it on as it is. */

export type Point = number[];
export type Curves = Record<string, Point[]>;
export type Branch = {
  parent: number | null;
  rule: string;
  rows: number | null;
  value: number | null;
  label: string;
  leaf: boolean;
};
export type Tree = { nodes: Branch[]; unit: string; number: number };
export type Profit = Record<"true_positive" | "false_positive" | "false_negative" | "true_negative", number>;
export type Loss = { feature: string; loss: number; spread: number };
export type Effect = { feature: string; average: number; points: [number, number | null][] };
export type Dependence = {
  feature: string;
  values: (number | string)[];
  average: Record<string, number[]>;
  lines: number[][];
};
export type Grouping = {
  column: string;
  groups: { value: string; rows: number; metrics: Record<string, number> }[];
};
export type Treatment = {
  value: string;
  rows: number;
  selected: number;
  found: number | null;
  alarmed: number | null;
  right: number | null;
};
export type Comparison = {
  column: string;
  outcome: string;
  groups: Treatment[];
  measures: Record<string, number>;
};
export type Warning = { code: string; message: string };
export type ClassScore = { label: string; precision: number; recall: number; f1: number; rows: number };

/** One series. Each list has a value for every one of the times. */
export type Line = {
  key: string[];
  actual: (number | null)[];
  predicted: (number | null)[];
  low: (number | null)[];
  high: (number | null)[];
};
export type Forecast = {
  time: string;
  /** The columns that tell the series apart. */
  series: string[];
  /** How far the steps are apart, such as `day`. */
  every: string;
  horizon: number;
  gap: number;
  season: number;
  /** The columns whose coming values somebody can plan. */
  known: string[];
  /** The share of the cases that the range holds. */
  level: number | null;
  count: number;
  missing: number;
  windows: { start: string; end: string; metrics: Record<string, number>; choosing: boolean }[];
  steps: { step: number; metrics: Record<string, number> }[];
  /** The largest series first. Empty for a single one, and for somebody who may see no rows. */
  scores: { key: string[]; rows: number; metrics: Record<string, number> }[];
  times: string[];
  /** The place in `times` at which the future begins. */
  ahead: number;
  lines: Line[];
  assumed: string[];
};

export type Report = {
  rows: number;
  metric: string;
  /** The metrics of which less is better. */
  minimized: string[];
  outcomes: string[];
  curves: Curves;
  /** With more than two classes: the curves of each against all others. */
  class_curves: Record<string, Curves>;
  classes: ClassScore[];
  confusion: { labels: string[]; counts: number[][] } | null;
  threshold: number | null;
  /** Threshold, true positives, false positives, false negatives and true negatives. */
  thresholds: [number, number, number, number, number][];
  profit: Profit | null;
  importance: [string, number][];
  losses: Loss[];
  effects: Effect[];
  dependence: Dependence[];
  groups: Grouping[];
  fairness: Comparison[];
  mistakes: Tree | null;
  warnings: Warning[];
  forecast: Forecast | null;
};

const EMPTY: Report = {
  rows: 0,
  metric: "",
  minimized: [],
  outcomes: [],
  curves: {},
  class_curves: {},
  classes: [],
  confusion: null,
  threshold: null,
  thresholds: [],
  profit: null,
  importance: [],
  losses: [],
  effects: [],
  dependence: [],
  groups: [],
  fairness: [],
  mistakes: null,
  warnings: [],
  forecast: null,
};

/** A report from an older version of the engine lacks what was added since. */
export const reportRead = (value: unknown): Report => ({ ...EMPTY, ...(value as Partial<Report> | null) });

/**
 * Colours of lines that lie over each other. Yellow is left out, because it looks like orange to many people,
 * and each line has a pattern as well.
 */
export const LINES = [
  { color: "var(--chart-2)", dash: "" },
  { color: "var(--chart-1)", dash: "8 3" },
  { color: "var(--chart-3)", dash: "2 3" },
  { color: "var(--chart-5)", dash: "10 3 2 3" },
];
export const MOST_LINES = LINES.length;

/** Numbers on an axis or in a sentence: as many digits as it takes to tell them apart. */
export const short = (value: number): string => {
  const size = Math.abs(value);
  if (size >= 10_000) return value.toLocaleString(language, { notation: "compact" });
  if (size >= 100 || Number.isInteger(value)) return Math.round(value).toLocaleString(language, { useGrouping: false });
  return value.toLocaleString(language, { maximumSignificantDigits: 3 });
};

/** A change with its sign, also when there is none. */
export const signed = (value: number, shown: (size: number) => string): string =>
  `${value > 0 ? "+" : value < 0 ? "−" : "±"}${shown(Math.abs(value))}`;
