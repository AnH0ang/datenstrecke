/** What a classifier with two classes does at a threshold, from the counts that its evaluation recorded. */
import type { ClassScore, Profit, Report } from "./report";

export type Counts = { at: number; tp: number; fp: number; fn: number; tn: number };

export const countsOf = (row: Report["thresholds"][number]): Counts => ({
  at: row[0],
  tp: row[1],
  fp: row[2],
  fn: row[3],
  tn: row[4],
});

const share = (part: number, whole: number) => (whole ? part / whole : 0);

/** The metrics that depend on the threshold. The area under a curve does not. */
export function metricsAt({ tp, fp, fn, tn }: Counts): Record<string, number> {
  const [precision, recall] = [share(tp, tp + fp), share(tp, tp + fn)];
  return {
    precision,
    recall,
    f1: share(2 * precision * recall, precision + recall),
    accuracy: share(tp + tn, tp + fp + fn + tn),
  };
}

/** How well each of the two classes is found. For the first one, the counts change their roles. */
export function classesAt({ tp, fp, fn, tn, at }: Counts, labels: string[]): ClassScore[] {
  const sides = [
    { at, tp: tn, fp: fn, fn: fp, tn: tp },
    { at, tp, fp, fn, tn },
  ];
  return sides.map((counts, index) => {
    const { precision = 0, recall = 0, f1 = 0 } = metricsAt(counts);
    return { label: labels[index] ?? "", precision, recall, f1, rows: counts.tp + counts.fn };
  });
}

/** The share of the rows that the model picks, such as the customers to call. */
export const pickedAt = ({ tp, fp, fn, tn }: Counts) => share(tp + fp, tp + fp + fn + tn);

/** What the predictions bring in, over all rows. */
export const profitAt = ({ tp, fp, fn, tn }: Counts, profit: Profit) =>
  tp * profit.true_positive + fp * profit.false_positive + fn * profit.false_negative + tn * profit.true_negative;

/** The place of the threshold with the highest score. Of several, it is the one in their middle. */
export function bestAt(rows: Counts[], score: (counts: Counts) => number): number {
  const scores = rows.map(score);
  const highest = Math.max(...scores);
  const places = scores.flatMap((value, place) => (value >= highest - 1e-9 ? [place] : []));
  return places[Math.floor((places.length - 1) / 2)] ?? 0;
}

export const NOTHING: Profit = { true_positive: 0, false_positive: 0, false_negative: 0, true_negative: 0 };

export const isWorth = (profit: Profit) => Object.values(profit).some((value) => value !== 0);
