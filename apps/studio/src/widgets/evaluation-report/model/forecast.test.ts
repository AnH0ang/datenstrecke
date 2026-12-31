import { expect, test } from "vitest";

import { answerPlace, keyShow, pointsOf, sameKey, scoresSort, stepsSay, timeShow } from "./forecast";
import type { Forecast } from "./report";

test("steps are said in the unit that people use", () => {
  expect(stepsSay(7, "day")).toBe("7 days");
  expect(stepsSay(1, "month")).toBe("1 month");
  expect(stepsSay(3, "15_minutes")).toBe("45 minutes");
});

test("a time is as exact as its step", () => {
  expect(timeShow("2026-05-28", "day")).toBe("28 May");
  expect(timeShow("2026-05-28", "day", true)).toBe("Thu, 28 May 2026");
  expect(timeShow("2026-05-01", "month")).toBe("May 2026");
  expect(timeShow("2026-05-28T09:30", "30_minutes")).toBe("28 May, 09:30");
});

const line = {
  key: ["mall"],
  actual: [1, 2, null, null],
  predicted: [null, 3, 4, 5],
  low: [null, 2, 3, 4],
  high: [null, 4, 5, 6],
};
const axis = { times: ["a", "b", "c", "d"], ahead: 2 };

test("a range needs both ends", () => {
  expect(pointsOf(axis, line).map((point) => point.range)).toEqual([null, [2, 4], [3, 5], [4, 6]]);
  expect(pointsOf(axis, { ...line, low: [], high: [] }).every((point) => point.range === null)).toBe(true);
});

test("other plans stand beside the usual forecast, and only in the future", () => {
  expect(pointsOf(axis, line).map(({ predicted, planned }) => [predicted, planned])).toEqual([
    [null, null],
    [3, null],
    [4, null],
    [5, null],
  ]);
  const planned = pointsOf(axis, line, [null, 3, 8, 9]);
  expect(planned.map((point) => [point.predicted, point.planned])).toEqual([
    [null, null],
    [3, null],
    [8, 4],
    [9, 5],
  ]);
});

test("an answer goes on where the past of the report ends", () => {
  const forecast = { ...axis, lines: [line] } as unknown as Forecast;
  const answer = {
    key: ["mall"],
    times: ["b", "c", "d"],
    ahead: 1,
    actual: [2, null, null],
    predicted: [null, 7, 8],
    low: [null, 6, 7],
    high: [null, 8, 9],
    usual: [null, 4, 5],
  };
  const placed = answerPlace(answer, forecast);
  expect([placed.times, placed.predicted, placed.usual]).toEqual([axis.times, [null, 3, 7, 8], [null, 3, 4, 5]]);
  expect(pointsOf(placed, placed, placed.usual).map((point) => point.planned)).toEqual([null, null, 7, 8]);
  // The report has not drawn this one.
  expect(answerPlace({ ...answer, key: ["kiosk"] }, forecast).times).toEqual(["b", "c", "d"]);
});

test("series are sorted by a metric, and one without it comes last", () => {
  const scores = [{ mase: 1 }, {}, { mase: 3 }, { mase: 2 }].map((metrics, index) => ({
    key: [String(index)],
    rows: 1,
    metrics: metrics as Record<string, number>,
  }));
  const keys = (worst: boolean) => scoresSort(scores, "mase", worst).map((score) => score.key[0]);
  expect(keys(true)).toEqual(["2", "3", "0", "1"]);
  expect(keys(false)).toEqual(["0", "3", "2", "1"]);
  expect(scoresSort(scores, "", true)).toBe(scores);
});

test("a series is named by all of its values", () => {
  expect(keyShow(["north", ""])).toBe("north · (empty)");
  expect([sameKey(["a", "b"], ["a", "b"]), sameKey(["a"], ["a", "b"])]).toEqual([true, false]);
});
