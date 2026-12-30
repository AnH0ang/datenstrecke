import { expect, test } from "vitest";

import { graphDerive } from "@/entities/flow";
import type { ComparisonCreateOutput, DataChangeListOutput, RunGetOutput, TestRunOutput } from "@/shared/api";

import { type Findings, isOver, proofFacts, proofOf, reached, rowsText } from "./proof";

const graph = graphDerive({
  "flows/a.yaml": `datasets:
  orders: {connection: files, path: orders.parquet}
  totals:
    checks: [{unique: [kind]}]
transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops: [{limit: 5}]
  report:
    type: query
    inputs: {data: totals}
    outputs: {data: out}
    ops: [{limit: 5}]
  learn:
    type: train
    inputs: {data: totals}
    outputs: {model: m}
    target: kind
  other:
    type: query
    inputs: {data: orders}
    outputs: {data: aside}
    ops: [{limit: 5}]
`,
});
type Step = RunGetOutput["nodes"][number];
const step = (node: string, status: string, outputs: string[], values: Partial<Step> = {}) =>
  ({
    node,
    type: "query",
    status,
    outputs,
    error: "",
    reason: "",
    finished_at: "2026-07-01T05:00:00Z",
    ...values,
  }) as Step;
const check = (node: string, status: string, detail = "") =>
  ({
    node,
    index: 0,
    type: "unique",
    label: "unique: kind",
    severity: "error",
    status,
    detail,
  }) as RunGetOutput["checks"][number];
const runOf = (nodes: Step[], values: Partial<RunGetOutput> = {}) =>
  ({ id: "r", status: "succeeded", error: "", nodes, checks: [], approvals: [], ...values }) as unknown as RunGetOutput;
const BUILT = [
  step("orders", "inlined", ["orders"]),
  step("sum_up", "built", ["totals"]),
  step("report", "built", ["out"]),
  step("learn", "kept", ["m"], { reason: "rebuilt only on request" }),
];

const side = (rows: number) => ({ fingerprint: `f${rows}`, rows, built_at: "2026-07-01T05:00:00Z" });
const change = (node: string, before: number | null, after: number): DataChangeListOutput["changes"][number] => ({
  node,
  before: before === null ? null : side(before),
  after: side(after),
  columns: [],
});
const compared = (rows: ComparisonCreateOutput["rows"]): ComparisonCreateOutput => ({
  before: 2,
  after: 3,
  rows,
  columns: [],
});
const tests = (...found: [transform: string, passed: boolean][]): TestRunOutput["tests"] =>
  found.map(([transform, passed]) => ({
    file: "tests/a.yaml",
    name: `test of ${transform}`,
    transform,
    passed,
    message: passed ? "" : "expected Hamburg",
  }));
const findings = (values: Partial<Findings> = {}): Findings => ({
  tests: { data: tests(["sum_up", true]) },
  changes: { data: [change("totals", 2, 3)] },
  comparisons: { totals: { data: compared({ keys: ["kind"], both: 2, added: 1, removed: 0, changed: 2 }) } },
  ...values,
});
const textsOf = (proof: ReturnType<typeof proofOf>) => proof.gaps.map((item) => item.text);

test("a good try says what differs from prod, and what nobody has checked", () => {
  const proof = proofOf(graph, ["sum_up"], runOf(BUILT, { checks: [check("totals", "passed")] }), findings());
  expect(proof).toMatchObject({ verdict: "good", built: 2, passed: 1, checks: [], testsPassed: 1, same: ["out"] });
  expect(proof.differences.map((item) => [item.dataset, item.text, rowsText(item)])).toEqual([
    ["totals", "2 changed, 1 added", "2 → 3 rows"],
  ]);
  expect(textsOf(proof)).toEqual(["Left as it was (rebuilt only on request): `m`.", "No check looks at it: `out`."]);
});

test("nothing names a row, prod has no snapshot, and no flow test runs what changed", () => {
  const proof = proofOf(
    graph,
    ["sum_up"],
    runOf(BUILT.slice(0, 3), { checks: [check("totals", "passed")] }),
    findings({
      tests: { data: tests(["other", true]) },
      changes: { data: [change("totals", 2, 3), change("out", null, 3)] },
      comparisons: { totals: { data: compared(null) } },
    }),
  );
  expect(proof.differences.map((item) => item.text)).toEqual(["Rows not compared", "New"]);
  expect(textsOf(proof)).toEqual([
    "Left as it was (rebuilt only on request): `m`.",
    "No check looks at it: `out`.",
    "No flow test covers it: `sum_up`.",
    "Not in prod yet, so there is nothing to compare with: `out`.",
    "Rows not compared, because nothing names one: `totals`. A `unique` check would help.",
  ]);
});

test("what could not be asked is a gap, and never a pass", () => {
  const proof = proofOf(graph, ["report"], runOf(BUILT.slice(0, 3)), {
    tests: { problem: "The interactive pool is offline" },
    changes: { problem: "Missing scope dataset:read in prod" },
    comparisons: {},
  });
  expect([proof.testsPassed, proof.differences, proof.same]).toEqual([0, [], []]);
  expect(proof.gaps).toEqual([
    { text: "No check looks at it: `out`." },
    { text: "The flow tests did not run.", problem: "The interactive pool is offline" },
    { text: "Nothing was compared with prod.", problem: "Missing scope dataset:read in prod" },
  ]);
  expect(
    textsOf(proofOf(graph, [], undefined, findings({ tests: { data: [] }, changes: { data: [] }, comparisons: {} }))),
  ).toEqual(["This branch has no flow tests."]);
});

test("a failed check fails the try, and what comes after it was not built", () => {
  const nodes = [
    step("sum_up", "failed", ["totals"], { error: "checks failed: unique" }),
    step("report", "skipped", ["out"]),
  ];
  const run = runOf(nodes, { status: "failed", checks: [check("totals", "failed", "2 rows")] });
  const proof = proofOf(graph, ["sum_up"], run, findings({ changes: { data: [] }, comparisons: {} }));
  expect([proof.verdict, proof.broken.length, proof.checks.length, proof.same]).toEqual(["failed", 1, 1, []]);
  expect(textsOf(proof)).toEqual(
    expect.arrayContaining([
      "Not compared, because the step failed: `totals`.",
      "Not built, because something before it failed: `out`.",
    ]),
  );
  // A flow test that fails is enough as well.
  const tested = proofOf(graph, ["sum_up"], runOf(BUILT), findings({ tests: { data: tests(["sum_up", false]) } }));
  expect(tested.verdict).toBe("failed");
});

test("a build that waits for a person is told, and is no pass", () => {
  const nodes = [step("sum_up", "waiting", ["totals"]), step("report", "queued", ["out"], { finished_at: null })];
  const approvals = [{ node: "totals", status: "waiting" }] as RunGetOutput["approvals"];
  const run = runOf(nodes, { status: "running", approvals, checks: [check("totals", "waiting")] });
  expect(isOver(run)).toBe(true);
  expect(isOver(runOf([step("sum_up", "running", ["totals"])], { status: "running", approvals }))).toBe(false);
  const proof = proofOf(graph, ["sum_up"], run, findings({ changes: { data: [] }, comparisons: {} }));
  expect([proof.verdict, proof.passed, proof.same]).toEqual(["held", 0, []]);
  expect(textsOf(proof)[0]).toMatch(/^Waits for an approval.*: `totals`\.$/);
});

test("only what comes from the change counts", () => {
  expect([...reached(graph, ["report"])].toSorted()).toEqual(["out", "report"]);
  const all = findings({ changes: { data: [change("aside", 1, 2), change("totals", 2, 3)] } });
  expect(proofOf(graph, ["sum_up"], runOf(BUILT), all).differences.map((item) => item.dataset)).toEqual(["totals"]);
});

test("a model that may not see rows reads numbers and names, and no value", () => {
  const nodes = [step("sum_up", "failed", ["totals"], { error: "Bad city Hamburg" })];
  const run = runOf(nodes, { status: "failed" });
  const proof = proofOf(graph, ["sum_up"], run, findings({ tests: { data: tests(["sum_up", false]) } }));
  const told = JSON.stringify(
    proofFacts(
      proof,
      (text) => text.replaceAll("Hamburg", "…"),
      () => ({}),
    ),
  );
  expect(told).not.toContain("Hamburg");
  expect(told).toContain('"changed":2');
  expect(told).toContain('"result":"failed"');
});
