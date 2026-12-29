/** What a training transform says about its feature columns, and what happens without it. */

import { t } from "@lingui/core/macro";

import type { Value } from "@/entities/flow";

import { type ColumnInfo, isNumber, isTime } from "./context";

export type Kind = "number" | "category" | "text" | "date";
export type Way = {
  kind?: Kind;
  missing?: string;
  fill?: string | number;
  flag?: boolean;
  encode?: string;
  scale?: string;
  parts?: string[];
  cycles?: string[];
  words?: number;
};
export type Option = { value: string; label: string };

/** Stands in a list of values for no setting. */
export const USUAL = "usual";
export const WORDS = 100;

export const KINDS: Record<Kind, string> = { number: t`Number`, category: t`Category`, text: t`Text`, date: "Date" };

/** How a column can be read, the usual way first. Empty for a type that no model learns from. */
export function kindsOf(type: string): Kind[] {
  if (isNumber(type) || type === "Boolean" || type === "Null") return ["number", "category"];
  if (/^(String|Categorical|Enum)/.test(type)) return ["category", "text"];
  return isTime(type) && !type.startsWith(t`Time`) ? ["date"] : [];
}

const MISSING: Record<string, string> = {
  median: t`Median`,
  mean: t`Mean`,
  most_frequent: t`Most frequent`,
  constant: t`This value`,
};
/** What a missing value can become, the usual way first. */
export const missingOf = (kind: Kind): Option[] =>
  kind === "text"
    ? []
    : kind === "category"
      ? [
          { value: USUAL, label: t`A value of its own` },
          ...["most_frequent", "constant"].map((value) => ({ value, label: MISSING[value]! })),
        ]
      : ["median", "mean", "most_frequent", ...(kind === "number" ? ["constant"] : [])].map((value) => ({
          value: value === "median" ? USUAL : value,
          label: MISSING[value]!,
        }));

export const ENCODINGS: Option[] = [
  { value: USUAL, label: t`A column per value` },
  { value: "ordinal", label: t`A number per value` },
  { value: "frequency", label: t`How frequent it is` },
  { value: "target", label: t`Average of the target` },
  { value: "native", label: t`As it is, for boosted trees` },
];
/** The ones that need neither a target nor boosted trees. */
export const ENCODINGS_UNLABELED = ENCODINGS.filter((item) => !["target", "native"].includes(item.value));

const SCALES: Record<string, string> = {
  standard: t`Standard`,
  min_max: t`From 0 to 1`,
  robust: t`Robust to outliers`,
  none: t`As it is`,
};
/** `scaled` says whether the algorithm needs numbers of the same size. Several algorithms leave it open. */
export const scalesOf = (scaled: boolean | undefined): Option[] => {
  const usual = scaled === undefined ? t`Standard if needed` : scaled ? SCALES.standard! : SCALES.none!;
  return [{ value: USUAL, label: usual }, ...Object.entries(SCALES).map(([value, label]) => ({ value, label }))];
};
/** Whether the numbers of a column can be scaled: some encodings only say yes or no. */
export const isScaled = (kind: Kind, way: Way) =>
  kind === "number" || kind === "date" || ["ordinal", "frequency", "target"].includes(way.encode ?? "");

export const PARTS: Record<string, string> = {
  year: t`Year`,
  quarter: t`Quarter`,
  month: t`Month`,
  week: t`Week`,
  day: t`Day`,
  day_of_year: t`Day of the year`,
  weekday: t`Weekday`,
  weekend: t`Weekend`,
  hour: t`Hour`,
  minute: t`Minute`,
};
const ONCE = ["year", "weekend"];
const CLOCK = ["hour", "minute"];
/** The parts that a date of this type has. */
export const partsOf = (type: string) => Object.keys(PARTS).filter((part) => type !== "Date" || !CLOCK.includes(part));
/** The parts that start again, so that the last one is next to the first one. */
export const cyclesOf = (type: string) => partsOf(type).filter((part) => !ONCE.includes(part));

/** What becomes of a date without a setting. */
export function partsUsual(type: string, scaled: boolean | undefined): { parts: string[]; cycles: string[] } {
  const clock = type === "Date" ? [] : ["hour"];
  return scaled
    ? { parts: ["year"], cycles: ["month", "weekday", ...clock] }
    : { parts: ["year", "month", "day", "weekday", ...clock], cycles: [] };
}

/** The parts of a date in a few words. */
export const partsShow = ({ parts = [], cycles = [] }: Way) =>
  [...parts.map((part) => PARTS[part] ?? part), ...cycles.map((part) => t`${PARTS[part] ?? part} as a circle`)].join(
    ", ",
  );

/** The settings after a change. What another kind cannot have goes away with the kind. Empty when nothing is left. */
export function wayChange(way: Way, change: Partial<Record<keyof Way, unknown>>): Way | undefined {
  const start: Way = "kind" in change ? {} : way;
  const next = Object.fromEntries(
    Object.entries({ ...start, ...change }).filter(
      ([, value]) =>
        value !== undefined && value !== USUAL && value !== false && !(Array.isArray(value) && !value.length),
    ),
  ) as Way;
  if (next.missing !== "constant") delete next.fill;
  if ("encode" in change && !isScaled("category", next)) delete next.scale;
  return Object.keys(next).length ? next : undefined;
}

/** A column of the table, as the transform treats it. */
export type Feature = ColumnInfo & {
  used: boolean;
  /** Why it cannot be chosen here. */
  reason?: string;
  kinds: Kind[];
  kind: Kind;
  way: Way;
};

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** Every column but the target, with whether the model learns from it. */
export function featuresOf(value: Value, columns: ColumnInfo[]): Feature[] {
  const named = list(value.features);
  const excluded = list(value.exclude);
  const ways = (value.prepare ?? {}) as Record<string, Way>;
  const rule = (value.validation ?? {}) as Value;
  const divides = [...list(rule.by), ...(typeof rule.order === "string" ? [rule.order] : [])];
  return columns
    .filter((column) => column.name !== value.target)
    .map((column) => {
      const { name, type } = column;
      const kinds = kindsOf(type);
      const way = ways[name] ?? {};
      const apart = named.includes(name)
        ? undefined
        : divides.includes(name)
          ? t`Divides the rows. Name it under Features to learn from it as well`
          : value.weight === name
            ? t`Says how much a row counts. Name it under Features to learn from it as well`
            : undefined;
      const reason = kinds.length ? apart : t`No model learns from ${type}. Turn it into a number or a text first`;
      return {
        ...column,
        used: named.length ? named.includes(name) : !excluded.includes(name) && !apart,
        ...(reason ? { reason } : {}),
        kinds,
        kind: way.kind ?? kinds[0] ?? "category",
        way,
      };
    });
}

/**
 * The fields that change when columns are used or left out. Their settings go away with them. A model needs something to
 * learn from, so the last column that is used stays.
 */
export function featuresUse(value: Value, features: Feature[], chosen: string[], on: boolean): Value {
  const left = features.filter((item) => item.used && !chosen.includes(item.name));
  const last = on || left.length ? undefined : features.find((item) => item.used)?.name;
  const names = chosen.filter((name) => name !== last);
  const named = list(value.features);
  const excluded = list(value.exclude);
  const ways = Object.fromEntries(
    Object.entries((value.prepare ?? {}) as Value).filter(([name]) => on || !names.includes(name)),
  );
  const without = (items: string[]) => items.filter((name) => !names.includes(name));
  const other = named.length
    ? { features: on ? [...without(named), ...names] : without(named) }
    : { exclude: on ? without(excluded) : [...without(excluded), ...names] };
  const lists = Object.fromEntries(
    Object.entries(other).map(([field, item]) => [field, item.length ? item : undefined]),
  );
  return { ...lists, prepare: Object.keys(ways).length ? ways : undefined };
}
