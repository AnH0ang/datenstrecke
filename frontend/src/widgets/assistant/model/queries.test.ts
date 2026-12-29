import { QueryClient } from "@tanstack/react-query";
import { tableFromArrays, tableToIPC } from "apache-arrow";
import { beforeEach, expect, test, vi } from "vitest";

import * as api from "@/shared/api";

import type { Desk } from "./desk";
import { warningsOf } from "./queries";
import { toolRun } from "./tools";

vi.mock("@/shared/api", async (load) => ({
  ...(await load<typeof api>()),
  nodeListOptions: vi.fn(),
  queryRun: vi.fn(),
}));

const state = (values: object) =>
  ({ role: "dataset", outdated: false, max_age: "", checks: [], trust: "", instead: "", ...values }) as never;
const NODES = [
  state({ node: "orders", snapshot: null }),
  state({
    node: "totals",
    snapshot: { built_at: "2026-12-28T04:00:00Z" },
    outdated: true,
    max_age: "26h",
    checks: [
      { status: "failed", severity: "error", label: "unique: [kind]" },
      { status: "passed", severity: "error", label: "row_count" },
    ],
  }),
];
const SQL = "SELECT kind, amount FROM totals";
const desk = (seesRows: boolean) =>
  ({ project: "shop", env: "prod", seesRows, editing: false, client: new QueryClient() }) as unknown as Desk;
const run = vi.mocked(api.queryRun as unknown as (options: unknown) => Promise<unknown>);

beforeEach(() => {
  vi.clearAllMocks();
  const rows = tableToIPC(tableFromArrays({ kind: ["a"], amount: Float64Array.of(4) }), "stream");
  const about = JSON.stringify({ total: 2, datasets: ["totals", "orders"] });
  run.mockResolvedValue({ data: rows.buffer, response: { headers: new Headers({ "X-Preview": about }) } });
  vi.mocked(api.nodeListOptions).mockReturnValue({
    queryKey: ["nodes"],
    queryFn: () => Promise.resolve({ nodes: NODES }),
  } as never);
});

test("an answer holds the rows, the datasets with their age, and what speaks against them", async () => {
  expect(await toolRun("query_run", { query: SQL }, desk(true))).toEqual({
    branch: "main",
    result: {
      columns: [
        { name: "kind", type: "String", numeric: false },
        { name: "amount", type: "Float64", numeric: true },
      ],
      rows: [["a", 4]],
      total: 2,
      datasets: [
        {
          dataset: "totals",
          built_at: "2026-12-28T04:00:00Z",
          warnings: ["Older than 26h, the age that it promises", "A check fails: unique: [kind]"],
        },
        { dataset: "orders", built_at: null, warnings: [] },
      ],
    },
  });
  expect(run.mock.calls[0]?.[0]).toMatchObject({ query: { env: "prod" }, body: { query: SQL, rows: 20 } });
});

test("without the right to see rows, a model writes the query and nothing runs", async () => {
  const answer = await toolRun("query_run", { query: SQL }, desk(false));
  expect(Object.keys(answer as object)).toEqual(["branch", "not_run"]);
  expect(run).not.toHaveBeenCalled();
});

test("a check that only warns and a deprecated dataset are named as well", () => {
  const checks = [{ status: "failed", severity: "warn", label: "usual: rows" }];
  expect(warningsOf(state({ checks, trust: "deprecated", instead: "sales" }))).toEqual([
    "A check warns: usual: rows",
    "Deprecated, use sales instead",
  ]);
});
