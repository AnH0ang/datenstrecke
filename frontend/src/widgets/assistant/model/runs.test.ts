import { beforeEach, expect, test, vi } from "vitest";

import { useFlowDocument } from "@/entities/flow";
import * as api from "@/shared/api";

import type { Desk } from "./desk";
import { checksRead, failureRead, logRead, runRead, runsRead } from "./runs";

vi.mock("@/shared/api", async (load) => ({
  ...(await load<typeof api>()),
  checkList: vi.fn(),
  fileGet: vi.fn(),
  flowFileList: vi.fn(),
  logList: vi.fn(),
  runGet: vi.fn(),
  runList: vi.fn(),
}));

const ID = "0198c0de-0000-7000-8000-00000000abcd";
const FLOW = `transforms:
  load:
    type: python
    inputs: {data: orders}
    outputs: {data: clean}
    function: steps.load:run
`;
const check = {
  node: "clean",
  index: 0,
  type: "freshness",
  label: "freshness: day",
  severity: "error",
  status: "failed",
  detail: "newest value is 2026-12-01 05:00",
};
const run = {
  id: ID,
  commit: "abcdef1234",
  status: "failed",
  error: "",
  trigger: "",
  starter: "olga@example.com",
  created_at: "2026-12-28T05:00:00Z",
  started_at: null,
  duration: 1.234,
  targets: [],
  params: {},
  approvals: [],
  checks: [check, { ...check, type: "unique", label: "unique: [id]", detail: "3 rows repeat an earlier key" }],
  nodes: [
    { node: "orders", type: "input", outputs: ["orders"], status: "reused", error: "" },
    {
      node: "load",
      type: "python",
      outputs: ["clean"],
      status: "failed",
      reason: "definition changed",
      attempts: 1,
      rows: null,
      duration: 1,
      error: "ValueError: Bad city Hamburg",
    },
  ],
};

const deskOf = (seesRows: boolean) =>
  ({ project: "shop", env: "work", branch: "work", open: "", flow: "flows/a.yaml", seesRows }) as Desk;
const answers = (call: unknown, data: unknown) => vi.mocked(call as () => Promise<unknown>).mockResolvedValue({ data });

beforeEach(() => {
  vi.clearAllMocks();
  answers(api.runGet, run);
  answers(api.runList, { results: [run] });
  answers(api.checkList, { current: [{ ...check, status: "passed" }, check], history: [] });
  answers(api.flowFileList, { commit: run.commit, files: [{ path: "flows/a.yaml", content: FLOW, hash: "" }] });
  answers(api.fileGet, {
    path: "steps/load.py",
    content: 'def run(data):\n    raise ValueError(f"Bad city {city}")\n',
  });
  answers(api.logList, { text: "row 1: Hamburg\nValueError: Bad city Hamburg\n", cursor: 1 });
  useFlowDocument.getState().open("shop@work", "newer", [{ path: "flows/a.yaml", content: FLOW, hash: "" }]);
});

test("a model that may see rows gets the error, the log, the code and the checks of the step", async () => {
  const failure = await failureRead(deskOf(true), { run: ID, step: "load" }, []);
  expect(failure.step).toMatchObject({ error: "ValueError: Bad city Hamburg", writes: ["clean"] });
  expect(failure.log).toContain("row 1: Hamburg");
  expect(failure.code).toContain("def run(data)");
  expect(failure.definition).toContain("function: steps.load:run");
  expect(failure.definition_changed_since).toBe(false);
  expect(failure.checks_that_failed?.map((item) => item.found)).toEqual([check.detail, "3 rows repeat an earlier key"]);
  // Both are read as they were when the build ran.
  expect(vi.mocked(api.fileGet).mock.calls[0]?.[0]).toMatchObject({
    path: { path: "steps/load.py" },
    query: { ref: run.commit },
  });
});

test("a model that may not see rows gets no log and no value", async () => {
  const failure = await failureRead(deskOf(false), { run: ID, step: "load" }, []);
  expect(JSON.stringify(failure)).not.toMatch(/Hamburg|2026-12-01/);
  expect(failure.step?.error).toBe("ValueError: Bad city …");
  expect(failure.checks_that_failed?.map((item) => item.found)).toEqual([
    "newest value is …",
    "3 rows repeat an earlier key",
  ]);
  await expect(logRead(deskOf(false), { run: ID, node: "load", branch: "" })).rejects.toThrow("can quote rows");
  expect(api.logList).not.toHaveBeenCalled();
});

test("of a check about usual values, only the number of rows is told to a model that may not see rows", async () => {
  const before = "the median of the last 20 builds is 4,002, expected at most 4,617, fails above 5,000";
  const usual = (label: string, detail: string) => ({ ...check, type: "usual", label, detail });
  answers(api.checkList, {
    current: [
      usual("usual: rows", `6,200 rows, ${before}`),
      usual("usual: max of amount", `max of amount is 99,000, ${before}`),
      { ...check, type: "statistic", label: "statistic: max of amount", detail: "max of amount is 99,000" },
      { ...check, type: "exists_in", label: "exists_in: id in people", detail: "3 rows have no match in people" },
    ],
    history: [],
  });
  const flow = `${FLOW}datasets: {clean: {checks: [{statistic: {name: max, column: amount, max: 5}}]}}`;
  answers(api.flowFileList, { commit: run.commit, files: [{ path: "flows/a.yaml", content: flow, hash: "" }] });
  const { checks } = await checksRead(deskOf(false), { node: "", branch: "" });
  expect(checks.map((item) => item.found)).toEqual([
    `6,200 rows, ${before}`,
    "max of amount is …, the median of the last … builds is …, expected at most …, fails above …",
    "max of amount is …",
    "3 rows have no match in people",
  ]);
});

test("a flow that was edited since the build is no longer what failed", async () => {
  useFlowDocument.getState().edit((files) => ({ ...files, "flows/a.yaml": FLOW.replace("load:run", "load:other") }));
  expect((await failureRead(deskOf(true), { run: ID, step: "load" }, [])).definition_changed_since).toBe(true);
});

test("a run is found by the characters that the Studio shows, and nobody is named", async () => {
  const found = await runRead(deskOf(false), { run: "00abcd", branch: "main" });
  expect(vi.mocked(api.runGet).mock.calls[0]?.[0]).toMatchObject({ path: { run: ID }, query: { env: "prod" } });
  expect(found).toMatchObject({ shown_as: "00abcd", started_by: "a person", not_built_again: ["orders"] });
  expect(JSON.stringify(found)).not.toMatch(/olga|Hamburg/);
  await expect(runRead(deskOf(false), { run: "ffffff", branch: "" })).rejects.toThrow("No build ffffff on work");
});

test("the builds and the checks of the open branch, with what went wrong first", async () => {
  const { builds } = await runsRead(deskOf(false), { branch: "", node: "clean", failed: true });
  expect(builds).toHaveLength(1);
  expect(vi.mocked(api.runList).mock.calls[0]?.[0].query).toMatchObject({
    env: "work",
    node: "clean",
    status: "failed",
  });
  const { checks } = await checksRead(deskOf(false), { node: "", branch: "" });
  expect(checks.map((item) => item.status)).toEqual(["failed", "passed"]);
});
