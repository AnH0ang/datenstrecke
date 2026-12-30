/** The metrics of a model over the builds of its evaluations. */

import { t } from "@lingui/core/macro";

import type { Judged } from "@/entities/run";
import type { ModelQualityListOutput } from "@/shared/api";
import { count } from "@/shared/lib/format";

export type QualityBuild = ModelQualityListOutput["evaluations"][number]["builds"][number];

/** Every metric that was ever measured, in the order of the newest build. */
export const metricNames = (builds: QualityBuild[]): string[] => [
  ...new Set(builds.toReversed().flatMap(({ metrics }) => Object.keys(metrics))),
];

/** The metric that the evaluation is judged by comes first, or the main one of the model. */
export function metricFirst(builds: QualityBuild[], main: string): string {
  const names = metricNames(builds);
  const judged = builds.at(-1)?.bounds[0]?.metric;
  return [judged, main].find((name) => name && names.includes(name)) ?? names[0] ?? "";
}

/** One metric as a line over time, with the bounds that counted for each build. */
export const qualityLine = (builds: QualityBuild[], name: string): Judged[] =>
  builds.flatMap(({ metrics, bounds, version, rows, built_at }) => {
    const value = metrics[name];
    if (value === undefined) return [];
    const own = bounds.filter((bound) => bound.metric === name);
    const broken = own.find((bound) => bound.status === "failed");
    const closest = (side: "min" | "max" | "warn_min" | "warn_max") => {
      const known = own.flatMap((bound) => (bound[side] === null ? [] : [bound[side]]));
      if (!known.length) return null;
      return side.endsWith("min") ? Math.max(...known) : Math.min(...known);
    };
    return [
      {
        type: "metric",
        value,
        status: broken ? "failed" : "passed",
        severity: broken?.severity ?? "error",
        detail: version ? t`Version ${version}, on ${count(rows)} rows` : t`On ${count(rows)} rows`,
        bounds: {
          min: closest("min"),
          max: closest("max"),
          warn_min: closest("warn_min"),
          warn_max: closest("warn_max"),
        },
        created_at: built_at,
      },
    ];
  });

export type Trend = { now: number; before: number; since: string; worse: boolean; same: boolean };

/** How the newest value stands against the first one that its version had. Null for a single one. */
export function trendOf(builds: QualityBuild[], name: string): Trend | null {
  const measured = builds.filter(({ metrics }) => metrics[name] !== undefined);
  const last = measured.at(-1);
  const first = measured.find(({ version }) => version === last?.version);
  if (!last || !first || first === last) return null;
  const [now = 0, before = 0] = [last.metrics[name], first.metrics[name]];
  const moved = now - before;
  // Under half a percent, the difference is not worth a word.
  const same = Math.abs(moved) < 0.005 * Math.max(Math.abs(now), Math.abs(before));
  return { now, before, since: first.built_at, worse: last.minimized.includes(name) ? moved > 0 : moved < 0, same };
}
