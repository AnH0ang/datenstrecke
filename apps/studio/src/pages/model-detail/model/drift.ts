/** How the rows that a model scores have moved away from the ones that it learned from. */

import { t } from "@lingui/core/macro";

import type { Judged } from "@/entities/run";
import type { ModelDriftGetOutput, ModelDriftListOutput } from "@/shared/api";
import { figure } from "@/shared/lib/format";
import type { Tone } from "@/shared/kit";

export type Drift = ModelDriftGetOutput;
export type DriftColumn = Drift["columns"][number];
/** A dataset that has to do with the model, with all its builds. */
export type Scored = ModelDriftListOutput["datasets"][number];
export type DriftBuild = Scored["builds"][number];
type Measured = Pick<DriftColumn, "measure" | "value" | "max" | "warn" | "status">;

export const MEASURES: Record<DriftColumn["measure"], { title: string; hint: string }> = {
  psi: { title: "PSI", hint: t`The population stability index. It has no upper end, and from 0.2 on a change counts` },
  jensen_shannon: { title: t`Jensen-Shannon distance`, hint: t`From 0 for the same to 1 for nothing in common` },
  kolmogorov_smirnov: {
    title: t`Kolmogorov-Smirnov distance`,
    hint: t`The largest difference between the shares of the rows below any value, from 0 to 1`,
  },
  total_variation: { title: t`Total variation`, hint: t`The share of the rows that would have to change their value` },
};

export const STATES: Record<DriftColumn["status"], { title: string; tone: Tone }> = {
  failed: { title: t`Drifted`, tone: "destructive" },
  warned: { title: t`Slight drift`, tone: "warning" },
  passed: { title: t`Stable`, tone: "success" },
};

/** Of a column that the check leaves out. It is no reason to worry, whatever its value. */
const LEFT_OUT = { title: t`Not checked`, tone: "neutral" as Tone };

/** How a column stands, for a badge. */
export const stateOf = ({ judged, status }: Pick<DriftColumn, "judged" | "status">) =>
  judged ? STATES[status] : LEFT_OUT;

const RANK = { failed: 2, warned: 1, passed: 0 };

/** The part of its bound that a column has used up, which makes different measures comparable. */
export const reachOf = ({ value, max }: Pick<Measured, "value" | "max">) => value / max;

/** The worst columns first. */
export const columnsSort = <T extends Measured>(columns: T[]): T[] =>
  columns.toSorted((a, b) => RANK[b.status] - RANK[a.status] || reachOf(b) - reachOf(a));

/** The columns in the order of the list. Without a check, the usual bounds judge every one of them. */
export function columnsOf({ checked, columns }: Drift): DriftColumn[] {
  const all = checked ? columns : columns.map((column) => ({ ...column, judged: true }));
  return [...columnsSort(all.filter(({ judged }) => judged)), ...columnsSort(all.filter(({ judged }) => !judged))];
}

/** What the page says first: how it stands, and which columns are the reason. */
export function summaryOf(columns: (Measured & { name: string })[]) {
  const worst = columnsSort(columns)[0]?.status ?? "passed";
  return {
    state: STATES[worst],
    names: columnsSort(columns.filter(({ status }) => status !== "passed")).map((item) => item.name),
  };
}

/** A value with its measure and its bounds, as a sentence. */
export function measureText({ measure, value, max, warn }: Measured): string {
  const { title } = MEASURES[measure];
  return warn === null
    ? t`${title} ${figure(value)}, drifted from ${figure(max)} on`
    : t`${title} ${figure(value)}, drifted from ${figure(max)} on, slightly from ${figure(warn)} on`;
}

const NONE = { min: null, max: null, warn_min: null, warn_max: null };

/** What the builds measured of one column, as a line over time. */
export const driftLine = (builds: DriftBuild[], name: string): Judged[] =>
  builds.flatMap(({ columns, built_at, version }) => {
    const found = columns.find((column) => column.name === name);
    if (!found) return [];
    return [
      {
        type: "drift",
        value: found.value,
        status: found.status === "passed" ? "passed" : "failed",
        severity: found.status === "warned" ? "warn" : "error",
        detail: version && t`Scored by version ${version}`,
        bounds: { ...NONE, max: found.max, warn_max: found.warn },
        created_at: built_at,
      },
    ];
  });

/** The average prediction of each build. Nothing says how large it should be. */
export const averageLine = (builds: DriftBuild[], name: string): Judged[] =>
  builds.flatMap(({ averages, built_at, version }) => {
    const value = averages[name];
    return value === undefined
      ? []
      : [
          {
            type: "average",
            value,
            status: "passed",
            severity: "error",
            detail: version && t`Scored by version ${version}`,
            bounds: NONE,
            created_at: built_at,
          },
        ];
  });

/** Where another version took over. The first one counts too, once there is a second. */
export function versionMarks(builds: { built_at: string; version: string }[]) {
  const marks = builds.flatMap(({ built_at, version }, index) =>
    version && version !== builds[index - 1]?.version ? [{ created_at: built_at, label: `v${version}` }] : [],
  );
  return marks.length > 1 ? marks : [];
}

/**
 * The builds whose rows are still there, the newest first. A forced build once replaced the rows of the one before it, and
 * an old history still names both. Of these, only the last one can be looked at.
 */
export const buildsKept = (builds: DriftBuild[]): DriftBuild[] =>
  builds
    .filter((build) => build.kept)
    .toReversed()
    .filter((build, index, all) => all.findIndex((item) => item.fingerprint === build.fingerprint) === index);
