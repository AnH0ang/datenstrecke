/** Flow tests for a transform: what a model has to know to write one, and how its drafts run before a person sees them. */
import {
  fileParse,
  type FlowNode,
  type FlowTest,
  flowName,
  flowTestsAdd,
  flowTestsRead,
  isFlowTests,
  isTestable,
  MANIFEST,
  nodesCopy,
  overridesOf,
  paramsOf,
} from "@/entities/flow";
import { filesSave } from "@/features/file-save";
import { fileGet, fileList, testRun } from "@/shared/api";
import { plural } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";

import { checkedAs, type Desk, documentOf, nodeOf } from "./desk";
import { columnsLeftOut, fixtureFiles, type Given, type TestDraft, testProblems, testsDrafted } from "./flow-tests";
import { codeAt } from "./runs";

type TestFiles = {
  paths: string[];
  tests: FlowTest[];
  read: (path: string) => Promise<{ content: string; hash: string | null }>;
};

/** The files of the branch, and all of its tests. */
async function testFilesOf(desk: Desk): Promise<TestFiles> {
  const [path, query] = [{ project: desk.project }, { ref: desk.branch }];
  const { data } = await fileList({ path, query, throwOnError: true });
  const paths = data.files.map((file) => file.path);
  const read = async (file: string) =>
    paths.includes(file)
      ? (await fileGet({ path: { ...path, path: file }, query, throwOnError: true })).data
      : { content: "", hash: null };
  const texts = await Promise.all(paths.filter(isFlowTests).map(read));
  return { paths, read, tests: texts.flatMap(({ content }) => flowTestsRead(content)) };
}

function testedOf(desk: Desk, transform: string): FlowNode {
  const node = nodeOf(desk, transform, "transform");
  if (!isTestable(node))
    throw new Error(`A flow test cannot run a ${node.type}. It works for transforms on rows alone`);
  return node;
}

export async function testsRead(desk: Desk, transform: string) {
  const node = testedOf(desk, transform);
  const { files } = documentOf(desk);
  const { schemas } = await checkedAs(desk, files);
  const { tests } = await testFilesOf(desk);
  const columns = (slots: FlowNode["inputs"]) =>
    Object.fromEntries(slots.map(({ port, data }) => [port, schemas[data] ?? "not known, look at the problems first"]));
  const params = paramsOf(fileParse(files[MANIFEST] ?? "").value);
  const code = await codeAt(desk, desk.branch, textOf(node.value.function)).catch(() => "");
  return {
    definition: nodesCopy(files, [transform]),
    ...(code && { code }),
    inputs: columns(node.inputs),
    outputs: columns(node.outputs),
    params: Object.fromEntries(Object.entries(params).map(([name, param]) => [name, param.default])),
    tests_already_there: tests.filter((test) => test.transform === transform).map((test) => test.name),
  };
}

/** Runs drafts as if they were saved, on the flow as it is on the screen. */
async function testsTry(desk: Desk, file: string, text: string, drafts: Omit<TestDraft, "passed" | "message">[]) {
  const { base, files } = documentOf(desk);
  const { data } = await testRun({
    path: { project: desk.project },
    query: { env: desk.env },
    body: { overrides: { ...overridesOf(base, files), ...fixtureFiles(drafts), [file]: text } },
    throwOnError: true,
  });
  return drafts.map((draft): TestDraft => {
    const result = data.tests.find((item) => item.file === file && item.name === draft.test.name);
    if (!result) throw new Error(`${draft.test.name} did not run`);
    return { ...draft, passed: result.passed, message: result.message };
  });
}

const withTests = (text: string, drafts: Pick<TestDraft, "test" | "protects">[]) => {
  const next = flowTestsAdd(
    text,
    drafts.map(({ test, protects }) => ({ ...test, about: protects })),
  );
  if (next === null) throw new Error("The file of the flow tests is no valid YAML. The person has to repair it first");
  return next;
};

export async function testsPropose(desk: Desk, { transform, tests: given }: { transform: string; tests: Given[] }) {
  const node = testedOf(desk, transform);
  const { schemas } = await checkedAs(desk, documentOf(desk).files);
  const problems = given.flatMap((item) => testProblems(node, schemas, item));
  if (problems.length) throw new Error(problems.join(". "));
  const file = `tests/${flowName(node.file)}.yaml`;
  const there = await testFilesOf(desk);
  const drafts = testsDrafted(transform, given, { names: there.tests.map((test) => test.name), paths: there.paths });
  const tried = await testsTry(desk, file, withTests((await there.read(file)).content, drafts), drafts);
  // An error is no difference between rows. Often it comes from a column that the model has left out.
  tried.forEach(({ passed, message, test }, index) => {
    const lacking = columnsLeftOut(node, schemas, given[index] as Given);
    if (!passed && lacking.length && !message.includes("are different"))
      throw new Error(`${test.name} could not run: ${message}. It leaves out ${lacking.join(", ")}`);
  });
  const taken = await desk.review("tests", tried);
  if (taken.length) await testsSave(desk, file, `Test ${transform}`, taken);
  return {
    taken: `${taken.length} of ${plural(tried.length, "test")}`,
    ...(taken.length && { saved_in: file }),
    ran: tried.map(({ test, passed, message }) => ({ test: test.name, passed, ...(message && { message }) })),
  };
}

/** Only a click of the person leads here. Somebody else may have written into the file while they were reading. */
async function testsSave(desk: Desk, file: string, message: string, taken: TestDraft[]) {
  documentOf(desk);
  const { content, hash } = await (await testFilesOf(desk)).read(file);
  await filesSave(desk, message, [
    { path: file, content: withTests(content, taken), base_hash: hash },
    ...Object.entries(fixtureFiles(taken)).map(([path, text]) => ({ path, content: text, base_hash: null })),
  ]);
}
