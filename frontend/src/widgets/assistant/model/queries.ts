/** A question about the rows, as a query. All that a person sees of its result comes from the API, and not from a model. */
import { t } from "@lingui/core/macro";
import type { QueryClient } from "@tanstack/react-query";

import { branchOf } from "@/entities/environment";
import { type NodeState, nodeListOptions, queryRun } from "@/shared/api";
import { type Grid, rowsRead } from "@/shared/lib/arrow";

import type { Desk } from "./desk";

/** A dataset that a query has read, with the snapshot that it holds. */
export type Source = {
  dataset: string;
  /** Null for one that keeps no snapshot, so the query has read it where it is. */
  built_at: string | null;
  /** Why its rows may be wrong or old, in words. */
  warnings: string[];
};
export type Result = Grid & { total: number; datasets: Source[] };

/** The rows that go to a model, or that somebody sees below a query at once. */
const ROWS = 20;

/** What the API says against the rows of a dataset. */
export function warningsOf({ outdated, max_age, checks, trust, instead }: NodeState): string[] {
  return [
    ...(outdated ? [t`Older than ${max_age ?? ""}, the age that it promises`] : []),
    ...checks
      .filter((check) => check.status === "failed")
      .map((check) =>
        check.severity === "warn" ? t`A check warns: ${check.label}` : t`A check fails: ${check.label}`,
      ),
    ...(trust === "deprecated" ? [instead ? t`Deprecated, use ${instead} instead` : t`Deprecated`] : []),
  ];
}

/** Runs a query over the snapshots of an environment. */
export async function queryRead(
  { client, project, env }: { client: QueryClient; project: string; env: string },
  query: string,
  rows = ROWS,
): Promise<Result> {
  const address = { path: { project }, query: { env } };
  const found = await queryRun({ ...address, body: { query, rows }, parseAs: "blob", throwOnError: true });
  const { grid, about } = await rowsRead<{ total: number; datasets: string[] }>(found);
  const { nodes } = await client.fetchQuery({ ...nodeListOptions(address), staleTime: 0 });
  const datasets = about.datasets.map((dataset): Source => {
    const state = nodes.find((item) => item.role === "dataset" && item.node === dataset);
    return { dataset, built_at: state?.snapshot?.built_at ?? null, warnings: state ? warningsOf(state) : [] };
  });
  return { ...grid, total: about.total, datasets };
}

/** What the tool leaves in the chat. Without the right to see rows, the model has written a query and knows no result. */
export type Queried = { branch: string } & ({ result: Result } | { not_run: string });

export async function queryAnswer(desk: Desk, { query, rows }: { query: string; rows: number }): Promise<Queried> {
  const branch = branchOf(desk.env);
  if (!desk.seesRows)
    return {
      branch,
      not_run: "Rows must not be sent to you. The person can run the query with a click, and you don't get the result",
    };
  return { branch, result: await queryRead(desk, query, rows) };
}
