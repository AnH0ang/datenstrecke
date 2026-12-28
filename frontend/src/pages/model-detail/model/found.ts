/** Which tabs a version has, and what stands at the top of its page. That depends on what kind of model it is. */
import type { Version } from "@/shared/api";
import { count, metric, plural, share } from "@/shared/lib/format";

/** The tab with what such a version found or says. None for a classifier and a regressor. */
export const FOUND: Record<string, string> = {
  clustering: "Clusters",
  anomalies: "Anomalies",
  forecasting: "Forecast",
};

/** The tabs that compare predictions with the truth, or say how that went. */
const JUDGED = ["training", "evaluation", "explanations", "quality"];
/** The tabs that are about single rows. A forecast is about whole series. */
const ROWS = ["explanations", "what-if", "drift"];
const LACKING: Record<string, string[]> = { clustering: JUDGED, anomalies: JUDGED, forecasting: ROWS };

/** Whether a version of this kind has a tab. */
export const hasTab = (tab: string, task: string): boolean =>
  tab === "found" ? task in FOUND : !LACKING[task]?.includes(tab);

/** The tab that is open: the one that somebody chose, as long as this version has it. */
export function tabOf(chosen: string | null, task: string): string {
  const home = task in FOUND ? "found" : "versions";
  return chosen !== null && hasTab(chosen, task) ? chosen : home;
}

/** In one sentence: what a model without a target is for. */
export const purposeOf = ({ task, features }: Pick<Version, "task" | "features">): string =>
  `${task === "clustering" ? "Groups similar rows" : "Finds rows that are unlike the others,"} by ${plural(features.length, "feature")}.`;

const whole = (value: number | undefined) => (value === undefined ? "–" : count(value));

/** Two numbers about what it found: a title, the number, and how to read it. Empty for a model with a target. */
export function figuresOf({ task, metrics }: Pick<Version, "task" | "metrics">): [string, string, string][] {
  if (task === "clustering")
    return [
      ["Clusters", whole(metrics.clusters), "Groups of similar rows"],
      ["Silhouette", metric(metrics.silhouette), "From -1 to 1. Near 1, the clusters lie far apart"],
    ];
  if (task === "anomalies")
    return [
      ["Anomalies", whole(metrics.anomalies), "Marked rows among those it learned from"],
      ["Share", metrics.share === undefined ? "–" : share(metrics.share, 1), "How much of these rows that is"],
    ];
  return [];
}

/** How to read the main metric of a version. */
export const validationHint = (main: string, { task, version }: Pick<Version, "task" | "version">): string =>
  task !== "forecasting"
    ? `Version ${version}, on rows it did not learn from`
    : main === "mase"
      ? `Version ${version}. 1 is what usually changes from season to season`
      : `Version ${version}, on days it did not learn from`;
