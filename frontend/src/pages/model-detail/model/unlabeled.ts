/** What is different about a model that learned without a target. */
import type { Version } from "@/shared/api";
import { count, metric, plural, share } from "@/shared/lib/format";

/** The tab with what such a version found. None for a classifier and a regressor. */
export const FOUND: Record<string, string> = { clustering: "Clusters", anomalies: "Anomalies" };

/** The tabs that compare predictions with the truth, or say how that went. */
const JUDGED = ["training", "evaluation", "explanations", "quality"];

/** The tab that is open: the one that somebody chose, as long as this version has it. */
export function tabOf(chosen: string | null, task: string): string {
  const home = task in FOUND ? "found" : "versions";
  if (chosen === null || (chosen === "found" && home !== "found")) return home;
  return home === "found" && JUDGED.includes(chosen) ? home : chosen;
}

/** In one sentence: what the model is for. */
export const purposeOf = ({ task, features }: Pick<Version, "task" | "features">): string =>
  `${task === "clustering" ? "Groups similar rows" : "Finds rows that are unlike the others,"} by ${plural(features.length, "feature")}.`;

const whole = (value: number | undefined) => (value === undefined ? "–" : count(value));

/** Two numbers about what it found: a title, the number, and how to read it. */
export function figuresOf({ task, metrics }: Pick<Version, "task" | "metrics">): [string, string, string][] {
  if (task === "clustering")
    return [
      ["Clusters", whole(metrics.clusters), "Groups of similar rows"],
      ["Silhouette", metric(metrics.silhouette), "From -1 to 1. Near 1, the clusters lie far apart"],
    ];
  return [
    ["Anomalies", whole(metrics.anomalies), "Marked rows among those it learned from"],
    ["Share", metrics.share === undefined ? "–" : share(metrics.share, 1), "How much of these rows that is"],
  ];
}
