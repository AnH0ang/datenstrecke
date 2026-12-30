/** What a model gets to know about builds: only what helps to explain them, and no value of a row unless it may. */
import { branchOf, environmentOf } from "@/entities/environment";
import { graphDerive, nodesCopy } from "@/entities/flow";
import { isRead } from "@/entities/run";
import {
  checkList,
  type CheckResult,
  type Execution,
  fileGet,
  flowFileList,
  logList,
  planCreate,
  runGet,
  type RunGetOutput,
  runList,
  type RunListOutput,
} from "@/shared/api";
import { textOf } from "@/shared/lib/text";

import { type Desk, documentOf } from "./desk";
import { masked, wordsIn } from "./masking";

const MOST = 100;
/** Characters of a log or of a file of code. The reason of a failure stands at the end of a log. */
const LONGEST = 8000;
/**
 * Checks that say how many rows are wrong, or a metric. The others can name a value of a row, such as the newest day or
 * the largest amount.
 */
const COUNTING = new Set(
  "unique not_null accepted_values expr row_count share metric drift schema approval exists_in".split(" "),
);
/** `usual` can be about the number of rows, which is no value of a row either. */
const isCounting = (check: CheckResult) => COUNTING.has(check.type) || check.label === "usual: rows";

/** The last characters of the id, which is what the Studio shows. */
export const shownAs = (run: string) => run.slice(-6);

/** An object without what says nothing, because a model has to read all of it. */
const picked = <T extends object>(value: T) =>
  Object.fromEntries(
    Object.entries(value).filter(
      ([, item]) => item !== undefined && item !== null && item !== "" && !(Array.isArray(item) && !item.length),
    ),
  ) as Partial<T>;

const seconds = (duration: number | null) => (duration === null ? undefined : Math.round(duration * 10) / 10);

const addressOf = (desk: Desk, branch: string) => ({
  path: { project: desk.project },
  query: { env: branch ? environmentOf(branch) : desk.env },
  throwOnError: true as const,
});

/** Who started a build is a person's name, which a model does not need. */
const factsOf = (run: RunListOutput | RunGetOutput, clean: (text: string) => string) =>
  picked({
    run: run.id,
    shown_as: shownAs(run.id),
    status: run.status,
    error: clean(run.error),
    started_by: run.trigger ? `the trigger ${run.trigger}` : "a person",
    started_at: run.started_at ?? run.created_at,
    seconds: seconds(run.duration),
    targets: run.targets,
    params: Object.keys(run.params).length ? run.params : undefined,
    commit: run.commit.slice(0, 7),
  });

export const checkFacts = (check: CheckResult, clean: (text: string) => string) =>
  picked({
    dataset: check.node,
    check: check.label,
    severity: check.severity,
    status: check.status,
    found: isCounting(check) ? check.detail : clean(check.detail),
  });

const stepFacts = (step: Execution, clean: (text: string) => string) =>
  picked({
    step: step.node,
    type: isRead(step) ? "a dataset that is read from its connection" : step.type,
    writes: step.outputs,
    status: step.status,
    why_it_ran: step.reason,
    attempts: step.attempts > 1 ? step.attempts : undefined,
    rows: step.rows,
    seconds: seconds(step.duration),
    error: clean(step.error),
  });

/** The flows as they were when something was built. */
async function filesAt(desk: Pick<Desk, "project">, ref: string): Promise<Record<string, string>> {
  const { data } = await flowFileList({ path: { project: desk.project }, query: { ref }, throwOnError: true });
  return Object.fromEntries(data.files.map(({ path, content }) => [path, content]));
}

/** Takes values out of a text, for a model that may not see rows. The words of the project stay. */
function cleaner(desk: Pick<Desk, "seesRows">, texts: string[], columns: string[] = []): (text: string) => string {
  if (desk.seesRows) return (text) => text;
  const known = wordsIn([...texts, ...columns]);
  return (text) => masked(text, known);
}

export const cleanerAt = async (
  desk: Pick<Desk, "project" | "branch" | "seesRows">,
  ref: string,
  columns: string[] = [],
) => cleaner(desk, desk.seesRows ? [] : Object.values(await filesAt(desk, ref || desk.branch)), columns);

async function runFind(desk: Desk, id: string, branch: string): Promise<RunGetOutput> {
  const address = addressOf(desk, branch);
  let run = id;
  if (id.length < 32) {
    const { data } = await runList({ ...address, query: { ...address.query, limit: 200 } });
    const found = data.results.find((item) => item.id.endsWith(id));
    if (!found) throw new Error(`No build ${id} on ${branchOf(address.query.env)}. run_list gives the ids`);
    run = found.id;
  }
  return (await runGet({ ...address, path: { ...address.path, run } })).data;
}

export async function runsRead(desk: Desk, given: { branch: string; node: string; failed: boolean }) {
  const address = addressOf(desk, given.branch);
  const filters = { ...(given.node && { node: given.node }), ...(given.failed && { status: "failed" }) };
  const { data } = await runList({ ...address, query: { ...address.query, ...filters, limit: 15 } });
  const clean = await cleanerAt(desk, given.branch);
  return { branch: branchOf(address.query.env), builds: data.results.map((run) => factsOf(run, clean)) };
}

export async function runRead(desk: Desk, given: { run: string; branch: string }) {
  const run = await runFind(desk, given.run, given.branch);
  const clean = await cleanerAt(desk, run.commit);
  const idle = run.nodes.filter((step) => ["reused", "kept", "inlined"].includes(step.status));
  return {
    ...factsOf(run, clean),
    steps: run.nodes.filter((step) => !idle.includes(step)).map((step) => stepFacts(step, clean)),
    not_built_again: idle.map((step) => step.node),
    checks_not_passed: run.checks.filter((check) => check.status !== "passed").map((check) => checkFacts(check, clean)),
    waits_for_approval: run.approvals.filter((item) => item.status === "waiting").map((item) => item.node),
  };
}

const ended = (text: string) => (text.length > LONGEST ? `…${text.slice(-LONGEST)}` : text);
const begun = (text: string) => (text.length > LONGEST ? `${text.slice(0, LONGEST)}…` : text);

export async function logRead(desk: Desk, given: { run: string; node: string; branch: string }) {
  if (!desk.seesRows) throw new Error("A log can quote rows, which must not be sent");
  const address = addressOf(desk, given.branch);
  const run = (await runFind(desk, given.run, given.branch)).id;
  const query = { ...address.query, node: given.node, after: 0 };
  const { data } = await logList({ ...address, path: { ...address.path, run }, query });
  return { log: ended(data.text) || "The step wrote nothing to its log" };
}

export async function planRead(desk: Desk, given: { targets: string[]; branch: string }) {
  const { data } = await planCreate({ ...addressOf(desk, given.branch), body: { targets: given.targets } });
  return {
    branch: branchOf(data.environment),
    builds: data.steps.filter((step) => !step.settled).length,
    steps: data.steps
      .toSorted((left, right) => Number(left.settled) - Number(right.settled))
      .slice(0, MOST)
      .map(({ node, action, reason, usual_duration: usually }) =>
        picked({ node, action, reason, usual_seconds: seconds(usually) }),
      ),
    left_out: Math.max(data.steps.length - MOST, 0),
  };
}

const RANK: Record<string, number> = { failed: 0, waiting: 1, passed: 2 };

export async function checksRead(desk: Desk, given: { node: string; branch: string }) {
  const { data } = await checkList(addressOf(desk, given.branch));
  const clean = await cleanerAt(desk, given.branch);
  const found = data.current
    .filter((check) => !given.node || check.node === given.node)
    .toSorted((left, right) => (RANK[left.status] ?? 0) - (RANK[right.status] ?? 0));
  return {
    checks: found.slice(0, MOST).map((check) => ({ ...checkFacts(check, clean), at: check.created_at })),
    left_out: Math.max(found.length - MOST, 0),
  };
}

/** The code of the project that a python transform names, such as `steps.features:bin_recency`. */
export async function codeAt(desk: Desk, ref: string, name: string): Promise<string> {
  const path = `${name.split(":")[0]?.replaceAll(".", "/")}.py`;
  if (!name) return "";
  const { data } = await fileGet({ path: { project: desk.project, path }, query: { ref }, throwOnError: true });
  return begun(data.content);
}

export type Failure = Awaited<ReturnType<typeof failureRead>>;

/** Everything about a step that failed, or about a run that failed before its first step. */
export async function failureRead(desk: Desk, given: { run: string; step: string }, columns: string[]) {
  const run = await runFind(desk, given.run, "");
  const files = await filesAt(desk, run.commit);
  const step = run.nodes.find((item) => item.node === given.step);
  const node = graphDerive(files).byName[given.step];
  const [then, now] = [files, documentOf(desk).files].map((all) => (node ? nodesCopy(all, [node.name]) : ""));
  // A file that is gone or out of reach is no reason to explain nothing.
  const code = await codeAt(desk, run.commit, textOf(node?.value.function)).catch(() => "");
  const clean = cleaner(desk, [...Object.values(files), code], columns);
  const log =
    step && desk.seesRows ? (await logRead(desk, { run: run.id, node: step.node, branch: "" })).log : undefined;
  const checks = run.checks.filter((check) => check.status === "failed" && step?.outputs.includes(check.node));
  return {
    ...(step ? { step: stepFacts(step, clean) } : {}),
    ...(checks.length > 0 && { checks_that_failed: checks.map((check) => checkFacts(check, clean)) }),
    log: log ?? "Not given, because rows may not be sent to this model, and a log can quote them",
    definition: begun(then ?? ""),
    ...(code && { code }),
    definition_changed_since: then !== now,
    run: factsOf(run, clean),
  };
}
