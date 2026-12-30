/**
 * What is known after a try, and what is not. Every number in it comes from the API: from the build, from the flow tests
 * and from the comparison with `prod`. The model has no part in it.
 */

import { t } from "@lingui/core/macro";

import { summary } from "@/entities/comparison";
import type { FlowGraph, FlowNode } from "@/entities/flow";
import { isActive, reasonText } from "@/entities/run";
import type {
  CheckResult,
  ComparisonCreateOutput,
  DataChangeListOutput,
  RunGetOutput,
  TestRunOutput,
} from "@/shared/api";
import { count, rows as rowsOf } from "@/shared/lib/format";

/** An answer of the API, or why there is none. */
export type Answer<Data> = { data: Data } | { problem: string };
/** What is asked once the build has done what it can. */
export type Findings = {
  tests: Answer<TestRunOutput["tests"]>;
  changes: Answer<DataChangeListOutput["changes"]>;
  /** By dataset. Those that are new have none. */
  comparisons: Record<string, Answer<ComparisonCreateOutput>>;
};

/** Something that nobody has checked. Names stand in backticks. */
export type Gap = { text: string; /** An error, which can quote a value of a row. */ problem?: string };
export type Difference = {
  dataset: string;
  /** Rows in `prod`. Null when it is new. */
  before: number | null;
  after: number | null;
  rows: Pick<NonNullable<ComparisonCreateOutput["rows"]>, "added" | "removed" | "changed"> | null;
  /** In words: "12 changed, 3 added". */
  text: string;
  /** Columns that are new, gone or of another type. */
  columns: { name: string; before: string; after: string }[];
};
export type Proof = {
  /** `failed` and `warned` are what a check, a test or a step says. `held` waits for a person. */
  verdict: "good" | "warned" | "held" | "failed";
  /** Steps that ran, and steps whose snapshots were there already. */
  built: number;
  reused: number;
  /** Steps that did not come to a good end. Whatever comes after them is in the gaps. */
  broken: { step: string; error: string }[];
  /** Why the whole build ended early. */
  error: string;
  passed: number;
  /** The checks that did not pass. */
  checks: CheckResult[];
  testsPassed: number;
  testsFailed: TestRunOutput["tests"];
  differences: Difference[];
  /** Built, and still the same snapshot as in `prod`. */
  same: string[];
  gaps: Gap[];
};

/** Everything that comes from some nodes, with the nodes themselves. */
export function reached(graph: FlowGraph, names: string[]): Set<string> {
  const found = new Set<string>();
  const pending = names.filter((name) => graph.byName[name]);
  for (let name = pending.pop(); name; name = pending.pop()) {
    if (found.has(name)) continue;
    found.add(name);
    pending.push(...graph.edges.filter((edge) => edge.source === name).map((edge) => edge.target));
  }
  return found;
}

/** What is missing for some nodes, or nothing when there are none. The words fit one of them as well as several. */
const gap = (what: string, names: string[], more = ""): Gap[] =>
  names.length ? [{ text: `${what}: ${names.map((name) => `\`${name}\``).join(", ")}.${more}` }] : [];

/** Whether the build goes on only after a person has decided. */
export const isHeld = (run: RunGetOutput) =>
  isActive(run.status) &&
  run.approvals.some((approval) => approval.status === "waiting") &&
  !run.nodes.some((node) => node.status === "running");

/** Whether nothing more comes of a build for now. */
export const isOver = (run: RunGetOutput | undefined) => run !== undefined && (!isActive(run.status) || isHeld(run));

export function proofOf(
  /** The flow as it was built. */
  graph: FlowGraph,
  nodes: string[],
  /** Nothing when there was nothing to build. */
  run: RunGetOutput | undefined,
  { tests, changes, comparisons }: Findings,
): Proof {
  const touched = reached(graph, nodes);
  const executions = new Map(
    run?.nodes.flatMap(
      (item) => [[item.node, item], ...item.outputs.map((name) => [name, item])] as [string, typeof item][],
    ),
  );
  const statusOf = (name: string) => executions.get(name)?.status ?? "";
  const datasets = graph.nodes.filter((node) => node.role === "dataset" && touched.has(node.name));
  const within = (...statuses: string[]) =>
    datasets.filter((node) => statuses.includes(statusOf(node.name))).map((node) => node.name);
  const built = datasets.filter((node) => ["built", "reused"].includes(statusOf(node.name)));
  const tables = built.filter((node) => node.kind === "table");
  // Why the plan left something out, in the words of the engine. What it does not name at all waits to be asked for.
  const left = Map.groupBy(
    datasets.filter((node) => run && ["", "kept"].includes(statusOf(node.name))),
    (node) => executions.get(node.name)?.reason ?? "rebuilt only on request",
  );

  const checks = (run?.checks ?? []).filter((check) => check.status !== "passed");
  const waiting = (run?.approvals ?? []).filter((approval) => approval.status === "waiting").map((item) => item.node);
  const broken = (run?.nodes ?? [])
    .filter((item) => item.status === "failed")
    .map((item) => ({ step: item.node, error: item.error }));
  const known = new Set(run?.checks.map((check) => check.node));
  const unchecked = built.filter(
    (node) => !known.has(node.name) && !(Array.isArray(node.value.checks) && node.value.checks.length),
  );

  const tested = "data" in tests ? tests.data : [];
  const testsFailed = tested.filter((test) => !test.passed);
  const covered = new Set(tested.map((test) => test.transform));
  const untested = nodes.filter((name) => graph.byName[name]?.role === "transform" && !covered.has(name));

  const changed = "data" in changes ? changes.data.filter((item) => touched.has(item.node)) : [];
  const differences = changed.map(({ node, before, after, columns }): Difference => {
    const found = comparisons[node];
    const compared = found && "data" in found ? found.data : null;
    return {
      dataset: node,
      before: before?.rows ?? null,
      after: after.rows,
      rows: compared?.rows
        ? { added: compared.rows.added, removed: compared.rows.removed, changed: compared.rows.changed }
        : null,
      text: !before ? t`New` : compared?.rows ? sentence(compared) : t`Rows not compared`,
      columns,
    };
  });
  const isNew = (name: string) => changed.some((item) => item.node === name && !item.before);
  const keyless = changed
    .map((item) => item.node)
    .filter((name) => {
      const found = comparisons[name];
      return found && "data" in found && !found.data.rows;
    });

  const names = (nodes: FlowNode[]) => nodes.map((node) => node.name);
  const gaps: Gap[] = [
    ...gap(t`Waits for an approval, so it is not compared, and what comes after it is not built`, waiting),
    ...gap(t`Not compared, because the step failed`, within("failed")),
    ...gap(t`Not built, because something before it failed`, within("skipped")),
    ...[...left].flatMap(([reason, kept]) => gap(t`Left as it was (${reasonText(reason)})`, names(kept))),
    ...gap(t`No check looks at it`, names(unchecked)),
    ...("problem" in tests
      ? [{ text: t`The flow tests did not run.`, problem: tests.problem }]
      : tested.length
        ? gap(t`No flow test covers it`, untested)
        : [{ text: t`This branch has no flow tests.` }]),
    ...("problem" in changes ? [{ text: t`Nothing was compared with prod.`, problem: changes.problem }] : []),
    ...gap(t`Not in prod yet, so there is nothing to compare with`, names(tables).filter(isNew)),
    ...gap(t`Rows not compared, because nothing names one`, keyless, ` ${t`A \`unique\` check would help.`}`),
    ...Object.entries(comparisons).flatMap(([name, found]) =>
      "problem" in found ? [{ text: t`The rows of \`${name}\` were not compared.`, problem: found.problem }] : [],
    ),
    ...gap(t`Keeps no snapshot, so only what reads it was checked and compared`, within("inlined")),
    ...gap(t`Holds no rows to compare. Its page has the metrics`, names(built.filter((node) => node.kind !== "table"))),
  ];
  const failed = broken.length > 0 || testsFailed.length > 0 || run?.status === "failed" || run?.status === "cancelled";
  const listed = new Set(changed.map((item) => item.node));
  return {
    verdict: failed ? "failed" : waiting.length ? "held" : checks.length ? "warned" : "good",
    built: (run?.nodes ?? []).filter((item) => item.status === "built").length,
    reused: (run?.nodes ?? []).filter((item) => item.status === "reused").length,
    broken,
    error: run?.status === "cancelled" ? t`The build was cancelled` : (run?.error ?? ""),
    passed: (run?.checks.length ?? 0) - checks.length,
    checks: checks.filter((check) => check.status !== "waiting"),
    testsPassed: tested.length - testsFailed.length,
    testsFailed,
    differences,
    same: "data" in changes ? tables.map((node) => node.name).filter((name) => !listed.has(name)) : [],
    gaps,
  };
}

const sentence = (compared: ComparisonCreateOutput) => {
  const text = summary(compared);
  return text === t`None` ? t`The same rows` : text;
};

/** The rows of a dataset in both, such as "5,000 → 4,870 rows". */
export const rowsText = ({ before, after }: Difference) =>
  before === null || after === null || before === after
    ? after === null
      ? ""
      : rowsOf(after)
    : `${count(before)} → ${rowsOf(after)}`;

/** What a model gets to know about it. It holds no value of a row, unless the model may see rows. */
export function proofFacts(proof: Proof, clean: (text: string) => string, foundOf: (check: CheckResult) => object) {
  const { verdict, broken, error, passed, checks, testsPassed, testsFailed, differences, same, gaps } = proof;
  return {
    result: verdict === "good" ? "nothing failed" : verdict === "held" ? "waits for an approval" : verdict,
    ...(error && { error: clean(error) }),
    ...(broken.length && { steps_that_failed: broken.map((item) => ({ step: item.step, error: clean(item.error) })) }),
    checks_passed: passed,
    checks_not_passed: checks.map(foundOf),
    flow_tests_passed: testsPassed,
    flow_tests_failed: testsFailed.map(({ name, transform, message }) => ({
      name,
      transform,
      message: clean(message),
    })),
    compared_with_prod: differences.map(({ dataset, before, after, rows, columns }) => ({
      dataset,
      rows_in_prod: before,
      rows: after,
      ...rows,
      ...(columns.length && { columns }),
    })),
    same_as_in_prod: same,
    not_checked: gaps.map(({ text, problem }) => (problem ? `${text} ${clean(problem)}` : text)),
  };
}
