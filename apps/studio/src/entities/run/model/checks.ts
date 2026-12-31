import { t } from "@lingui/core/macro";

import type { CheckMeasure, CheckResult } from "@/shared/api";
import { language } from "@/shared/i18n";
import { eitherOf, figure } from "@/shared/lib/format";

type Bounds = CheckMeasure["bounds"];
/** What a line over time needs of a result. It need not come from a check of its own. */
export type Judged = Pick<CheckMeasure, "type" | "value" | "status" | "severity" | "detail" | "bounds" | "created_at">;

const SIDES = ["min", "max", "warn_min", "warn_max"] as const;
/** The checks that judge single rows, and can let some of them through. */
const TOLERANT = ["not_null", "unique", "accepted_values", "exists_in"];

/** Whether the rows that break a check can be shown. A bound for a mean or for a count has no such rows. */
export function hasRows({ type, status, value, detail }: CheckResult): boolean {
  // Rows that a tolerance lets through are worth a look as well.
  if (TOLERANT.includes(type)) return status === "failed" || Boolean(value);
  if (status !== "failed") return false;
  if (type === "statistic") return /^(min of .* at least|max of .* at most) /.test(detail);
  return type === "expr" || type === "share";
}

/** Whether a check has a number that is worth a line. */
export const isMeasured = (results: CheckMeasure[]) =>
  results.filter((item) => item.value !== null).length > 1 &&
  results.some(
    ({ type, bounds }) =>
      SIDES.some((side) => bounds[side] !== null) ||
      // Their results from before bounds were kept.
      ["metric", "drift", "row_count", "freshness"].includes(type),
  );

const percent = (value: number, more = 0) =>
  value.toLocaleString(language, { style: "percent", maximumSignificantDigits: 3 + more });
/** The age of a value counts from the end of the day of the run, and the words of a check from its start. */
const days = (value: number, more = 0) => {
  const passed = Math.max(value - 1, 0).toLocaleString(language, { maximumFractionDigits: 1 + more });
  return t`${passed} days`;
};
const isShare = ({ type, bounds: { max } }: Judged) =>
  type === "share" || (TOLERANT.includes(type) && max !== null && max > 0 && max < 1);

/** Writes the value of a check and its bounds as the text of the result does. */
function writerOf(result: Judged): (value: number) => string {
  const { value, status, bounds } = result;
  const write = result.type === "freshness" ? days : isShare(result) ? percent : figure;
  if (value === null || status !== "failed") return write;
  const broken = [
    ...[bounds.min, bounds.warn_min].filter((bound) => bound !== null && value < bound),
    ...[bounds.max, bounds.warn_max].filter((bound) => bound !== null && value > bound),
  ] as number[];
  // With the usual digits, 94.98% can read as 95%, and the failure as a pass.
  const more = Array.from({ length: 15 }, (_, digits) => digits).find((digits) =>
    broken.every((bound) => write(bound, digits) !== write(value, digits)),
  );
  return (number) => write(number, more);
}

/** The value of a check as text. */
export const valueText = (result: Judged | undefined) =>
  result && result.value !== null ? writerOf(result)(result.value) : "–";

/** The range without a warning. The bounds that warn are closer, but only one of both may be there. */
function rangeOf({ min, max, warn_min: low, warn_max: high }: Bounds): [number | null, number | null] {
  const known = (values: (number | null)[]) => values.filter((value) => value !== null);
  const [least, most] = [known([min, low]), known([max, high])];
  return [least.length ? Math.max(...least) : null, most.length ? Math.min(...most) : null];
}

/** The bounds of a check in words: what is expected, and beyond which lines of the chart it fails. */
export function boundsText(result: Judged, [bottom, top]: [number, number]) {
  const { min, max, warn_min: low, warn_max: high } = result.bounds;
  const [least, most] = rangeOf(result.bounds);
  if (least === null && most === null) return null;
  const write = writerOf(result);
  const expected =
    least === null
      ? t`at most ${write(most ?? 0)}`
      : most === null
        ? t`at least ${write(least)}`
        : t`${write(least)} to ${write(most)}`;
  const isDrawn = (bound: number) => bound >= bottom && bound <= top;
  const beyond = [
    ...(min !== null && isDrawn(min) ? [t`below ${write(min)}`] : []),
    ...(max !== null && isDrawn(max) ? [t`above ${write(max)}`] : []),
  ];
  return { expected, fails: low === null && high === null ? "" : eitherOf(beyond) };
}

/** The range without a warning, as far as the axis shows it. Null where nothing is known. */
export function expectedOf(bounds: Bounds, [bottom, top]: [number, number]): [number, number] | null {
  const [least, most] = rangeOf(bounds);
  if (least === null && most === null) return null;
  const inside = (value: number) => Math.min(Math.max(value, bottom), top);
  return [inside(least ?? bottom), inside(most ?? top)];
}

/**
 * The part of the axis to draw: the values, and the bounds near to them. A bound that is far away, such as one row for
 * a table of a million, would press the values into a flat line. It gets no line, and the legend leaves it out.
 */
export function axisOf(results: Pick<CheckMeasure, "value" | "bounds">[]): [number, number] {
  const values = results.flatMap(({ value }) => (value === null ? [] : [value]));
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const reach = 3 * Math.max(high - low, 0.05 * Math.max(Math.abs(low), Math.abs(high)));
  const isNear = (bound: number) => bound >= low - reach && bound <= high + reach;
  // Bounds that were learned move. The newest one says whether its line is worth the space.
  const near = SIDES.flatMap((side) => {
    const known = results.flatMap(({ bounds }) => (bounds[side] === null ? [] : [bounds[side]]));
    const last = known.at(-1);
    return last !== undefined && isNear(last) ? known.filter(isNear) : [];
  });
  const [bottom, top] = [Math.min(low, ...near), Math.max(high, ...near)];
  const space = (top - bottom || Math.abs(top) || 1) * 0.08;
  return [bottom - space, top + space];
}

/** Round numbers on an axis, about five of them. */
export function ticksOf([bottom, top]: [number, number]): number[] {
  const rough = (top - bottom) / 5;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = size * ([1, 2, 5, 10].find((part) => size * part >= rough) ?? 10);
  const first = Math.ceil(bottom / step);
  return Array.from({ length: Math.floor(top / step) - first + 1 }, (_, place) =>
    // Without this, 0.3 is 0.30000000000000004.
    Number(((first + place) * step).toPrecision(12)),
  );
}
