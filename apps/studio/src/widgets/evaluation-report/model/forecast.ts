/** What the pictures of a forecast are made of. */
import { t } from "@lingui/core/macro";
import { parseISO } from "date-fns";

import { dated, units } from "@/shared/lib/format";

import type { Forecast, Line } from "./report";

/** `5_minutes` as a number and a word. */
const stepOf = (every: string): [number, string] => {
  const [, number, word = every] = /^(\d+)_(\w+?)s?$/.exec(every) ?? [];
  return [Number(number ?? 1), word];
};

/** So many steps in words: `7 days`, or `45 minutes` for three steps of a quarter of an hour. */
export const stepsSay = (count: number, every: string): string => {
  const [number, word] = stepOf(every);
  return units(count * number, word);
};

const SHORT: Record<string, string> = { month: "MMM yyyy", quarter: "QQQ yyyy", year: "yyyy" };

/** A time on the axis, as exact as its step needs it. */
export const timeShow = (time: string, every: string, full = false): string => {
  const [, word] = stepOf(every);
  const clock = word === "minute" || word === "hour";
  return dated(parseISO(time), clock ? "{day}, HH:mm" : (SHORT[word] ?? (full ? "EEE, {day} yyyy" : "{day}")));
};

/** What a series is called. A single one has no name. */
export const keyShow = (key: string[]): string => key.map((value) => value || t`(empty)`).join(" · ");

export const sameKey = (one: string[], other: string[]): boolean =>
  one.length === other.length && one.every((value, index) => value === other[index]);

export type ForecastPoint = {
  time: string;
  actual: number | null;
  predicted: number | null;
  range: [number, number] | null;
  planned: number | null;
};

/**
 * A line as points. `usual` is what was forecast before somebody changed the plans: then that is the forecast, and the
 * line itself shows the plans, from the first step to come on.
 */
export const pointsOf = (
  { times, ahead }: Pick<Forecast, "times" | "ahead">,
  { actual, predicted, low, high }: Line,
  usual: (number | null)[] = [],
): ForecastPoint[] =>
  times.map((time, index) => {
    const [least, most] = [low[index] ?? null, high[index] ?? null];
    return {
      time,
      actual: actual[index] ?? null,
      predicted: (usual.length ? usual : predicted)[index] ?? null,
      range: least === null || most === null ? null : [least, most],
      planned: usual.length && index >= ahead ? (predicted[index] ?? null) : null,
    };
  });

type Answer = Pick<Forecast, "times" | "ahead"> & Line & { usual: (number | null)[] };

/**
 * An answer about a series on the axis of the report. The report knows how the series was forecast in the past, and the
 * answer how it goes on. A series that the report has not drawn keeps the axis of the answer.
 */
export function answerPlace(answer: Answer, forecast: Forecast): Answer {
  const line = forecast.lines.find(({ key }) => sameKey(key, answer.key));
  if (!line) return answer;
  const join = (past: (number | null)[], coming: (number | null)[]) => [
    ...past.slice(0, forecast.ahead),
    ...coming.slice(answer.ahead),
  ];
  return {
    key: line.key,
    times: forecast.times,
    ahead: forecast.ahead,
    actual: line.actual,
    predicted: join(line.predicted, answer.predicted),
    low: join(line.low, answer.low),
    high: join(line.high, answer.high),
    usual: answer.usual.length ? join(line.predicted, answer.usual) : [],
  };
}

/** The series by a metric, the worst first or the best. */
export function scoresSort(scores: Forecast["scores"], by: string, worst: boolean): Forecast["scores"] {
  if (!by) return scores;
  const of = (score: Forecast["scores"][number]) => score.metrics[by];
  // A series without the metric is neither good nor bad.
  return scores.toSorted((a, b) => {
    const [one, other] = [of(a), of(b)];
    if (one === undefined || other === undefined) return Number(one === undefined) - Number(other === undefined);
    return worst ? other - one : one - other;
  });
}
