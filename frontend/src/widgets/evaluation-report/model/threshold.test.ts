import { describe, expect, it } from "vitest";

import { bestAt, classesAt, countsOf, isWorth, metricsAt, NOTHING, pickedAt, profitAt } from "./threshold";

const rows = (
  [
    [0.2, 10, 20, 0, 70],
    [0.4, 9, 6, 1, 84],
    [0.5, 9, 6, 1, 84],
    [0.6, 9, 6, 1, 84],
    [0.9, 2, 0, 8, 90],
  ] as [number, number, number, number, number][]
).map(countsOf);

describe("a threshold", () => {
  it("gives the metrics of its counts", () => {
    const found = metricsAt(rows[1]!);
    expect(found.precision).toBeCloseTo(0.6);
    expect(found.recall).toBeCloseTo(0.9);
    expect(found.f1).toBeCloseTo(0.72);
    expect(found.accuracy).toBeCloseTo(0.93);
    expect(pickedAt(rows[1]!)).toBeCloseTo(0.15);
  });

  it("says how well each of the two classes is found", () => {
    const [no, yes] = classesAt(rows[1]!, ["False", "True"]);
    expect(yes).toMatchObject({ label: "True", rows: 10 });
    expect(yes!.recall).toBeCloseTo(0.9);
    expect(no).toMatchObject({ label: "False", rows: 90 });
    expect(no!.precision).toBeCloseTo(84 / 85);
    expect(no!.recall).toBeCloseTo(84 / 90);
  });

  it("divides by nothing without a problem", () => {
    expect(metricsAt({ at: 0.99, tp: 0, fp: 0, fn: 5, tn: 5 })).toMatchObject({ precision: 0, recall: 0, f1: 0 });
  });

  it("is best in the middle of equal ones", () => {
    expect(bestAt(rows, (counts) => metricsAt(counts).f1!)).toBe(2);
  });

  it("follows what the predictions are worth", () => {
    const missed = { ...NOTHING, true_positive: 100, false_positive: -1, false_negative: -500 };
    const alarms = { ...NOTHING, true_positive: 10, false_positive: -100 };
    expect(profitAt(rows[0]!, missed)).toBe(980);
    expect(bestAt(rows, (counts) => profitAt(counts, missed))).toBe(0);
    expect(bestAt(rows, (counts) => profitAt(counts, alarms))).toBe(4);
    expect([isWorth(missed), isWorth(NOTHING)]).toEqual([true, false]);
  });
});
