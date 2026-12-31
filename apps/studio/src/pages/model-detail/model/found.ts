/** Which tabs a version has, and what stands at the top of its page. That depends on what kind of model it is. */

import { plural, t } from "@lingui/core/macro";

import type { Version } from "@/shared/api";
import { count, metric, share } from "@/shared/lib/format";

/** The tab with what such a version found or says. None for a classifier and a regressor. */
export const FOUND: Record<string, string> = {
  clustering: t`Clusters`,
  anomalies: t`Anomalies`,
  forecasting: t`Forecast`,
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
  task === "clustering"
    ? plural(features.length, { one: "Groups similar rows by # feature.", other: "Groups similar rows by # features." })
    : plural(features.length, {
        one: "Finds rows that are unlike the others, by # feature.",
        other: "Finds rows that are unlike the others, by # features.",
      });

const whole = (value: number | undefined) => (value === undefined ? "–" : count(value));

/** Two numbers about what it found: a title, the number, and how to read it. Empty for a model with a target. */
export function figuresOf({ task, metrics }: Pick<Version, "task" | "metrics">): [string, string, string][] {
  if (task === "clustering")
    return [
      [t`Clusters`, whole(metrics.clusters), t`Groups of similar rows`],
      [t`Silhouette`, metric(metrics.silhouette), t`From -1 to 1. Near 1, the clusters lie far apart`],
    ];
  if (task === "anomalies")
    return [
      [t`Anomalies`, whole(metrics.anomalies), t`Marked rows among those it learned from`],
      [t`Share`, metrics.share === undefined ? "–" : share(metrics.share, 1), t`How much of these rows that is`],
    ];
  return [];
}

/** How to read the main metric of a version. */
export const validationHint = (main: string, { task, version }: Pick<Version, "task" | "version">): string =>
  task !== "forecasting"
    ? t`Version ${version}, on rows it did not learn from`
    : main === "mase"
      ? t`Version ${version}. 1 is what usually changes from season to season`
      : t`Version ${version}, on days it did not learn from`;
