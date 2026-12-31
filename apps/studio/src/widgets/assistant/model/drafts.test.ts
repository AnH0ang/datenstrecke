import { QueryClient } from "@tanstack/react-query";
import { beforeEach, expect, test, vi } from "vitest";

import { graphDerive, useFlowDocument } from "@/entities/flow";
import * as api from "@/shared/api";

import type { Desk, Drafts } from "./desk";
import { toolRun, TOOLS } from "./tools";

vi.mock("@/shared/api", async (load) => ({
  ...(await load<typeof api>()),
  checkProposalList: vi.fn(),
  checkRun: vi.fn(),
  commitCreate: vi.fn(),
  fileGet: vi.fn(),
  fileList: vi.fn(),
  flowFileList: vi.fn(),
  previewCreate: vi.fn(),
  testRun: vi.fn(),
}));

type Call = (options: unknown) => Promise<unknown>;
const mocked = (call: unknown) => vi.mocked(call as Call);

const PATH = "flows/a.yaml";
const FLOW = `datasets:
  totals:
    checks:
      - unique: [kind]
transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops: []
`;
const TESTS = "old:\n  transform: sum_up\n  inputs: {data: fixtures/a.csv}\n  expect: {data: fixtures/b.csv}\n";
const SCHEMAS = { orders: { kind: "String", amount: "Float64" }, totals: { kind: "String", amount: "Float64" } };
const SUGGESTIONS = [
  { title: "kind is unique", reason: "", check: { unique: ["kind"] } },
  { title: "No nulls in kind, amount", reason: "No null in 2 rows", check: { not_null: ["kind", "amount"] } },
];
const draft = {
  name: "sums",
  protects: "A wrong sum would reach accounting",
  inputs: { data: [{ kind: "a", amount: 1 }] },
  expect: { data: [{ kind: "a", amount: 1 }] },
};

/** What the person was shown, and what they take. */
let shown: Drafts[keyof Drafts][] = [];
let take: (item: Drafts[keyof Drafts]) => boolean = () => true;
const deskOf = (values: Partial<Desk> = {}): Desk => ({
  project: "shop",
  env: "work",
  branch: "work",
  open: PATH,
  flow: PATH,
  seesRows: false,
  editing: true,
  client: new QueryClient(),
  edit: (change) => useFlowDocument.getState().edit(change),
  allow: () => Promise.resolve(false),
  review: (_, items) => {
    shown = items;
    return Promise.resolve(items.filter(take));
  },
  ...values,
});

beforeEach(() => {
  vi.clearAllMocks();
  [shown, take] = [[], () => true];
  useFlowDocument.getState().open("shop@work", "c0", [{ path: PATH, hash: "h0", content: FLOW }]);
  mocked(api.checkRun).mockResolvedValue({ data: { diagnostics: [], schemas: SCHEMAS, steps: {}, ops: {} } });
  mocked(api.checkProposalList).mockResolvedValue({ data: { proposals: SUGGESTIONS } });
  mocked(api.flowFileList).mockResolvedValue({ data: { files: [{ path: PATH, content: FLOW }] } });
  mocked(api.fileList).mockResolvedValue({ data: { files: [{ path: PATH }, { path: "tests/a.yaml" }] } });
  mocked(api.fileGet).mockResolvedValue({ data: { content: TESTS, hash: "t0" } });
  mocked(api.testRun).mockResolvedValue({
    data: { tests: [{ file: "tests/a.yaml", name: "sums", passed: true, message: "" }] },
  });
});

const checksNow = () => graphDerive(useFlowDocument.getState().files).byName.totals?.value.checks;

test("checks are chosen from the ones of the engine, and only the taken ones get into the flow", async () => {
  const suggested = await toolRun("checks_suggested", { dataset: "totals" }, deskOf());
  // The first one is there already.
  expect(suggested).toMatchObject({ suggestions: [{ number: 2, about: ["not_null kind", "not_null amount"] }] });
  const checks = [{ suggestion: 2, reason: "Every kind is billed", check: { not_null: ["kind"] } }];
  take = () => false;
  expect(await toolRun("checks_propose", { dataset: "totals", checks }, deskOf())).toMatchObject({
    taken: "0 of 1 check",
  });
  expect(checksNow()).toEqual([{ unique: ["kind"] }]);
  take = () => true;
  await toolRun("checks_propose", { dataset: "totals", checks }, deskOf());
  expect(shown).toMatchObject([{ title: "No nulls in kind", found: "No null in 2 rows" }]);
  expect(checksNow()).toEqual([{ unique: ["kind"] }, { not_null: ["kind"] }]);
  expect(api.commitCreate).not.toHaveBeenCalled();
  // One that is there already, or that nobody suggested, is none.
  const again = { dataset: "totals", checks: [{ suggestion: 1, reason: "", check: {} }] };
  await expect(toolRun("checks_propose", again, deskOf())).rejects.toThrow("There is no suggestion 1");
});

test("a flow test runs before the person sees it, and is saved only when they take it", async () => {
  take = () => false;
  const asked = { transform: "sum_up", tests: [draft] };
  expect(await toolRun("flow_tests_propose", asked, deskOf())).toEqual({
    taken: "0 of 1 test",
    ran: [{ test: "sums", passed: true }],
  });
  const [[sent]] = mocked(api.testRun).mock.calls as [[{ body: { overrides: Record<string, string> } }]];
  const { overrides } = sent.body;
  expect(Object.keys(overrides)).toEqual([
    "tests/fixtures/sums_data.csv",
    "tests/fixtures/sums_expected.csv",
    "tests/a.yaml",
  ]);
  expect(overrides["tests/a.yaml"]).toContain(TESTS);
  expect(shown).toMatchObject([{ passed: true, protects: draft.protects }]);
  expect(api.commitCreate).not.toHaveBeenCalled();

  take = () => true;
  expect(await toolRun("flow_tests_propose", asked, deskOf())).toMatchObject({ saved_in: "tests/a.yaml" });
  expect(mocked(api.commitCreate).mock.calls[0]?.[0]).toMatchObject({
    body: {
      branch: "work",
      files: [
        { path: "tests/a.yaml", base_hash: "t0", content: overrides["tests/a.yaml"] },
        { path: "tests/fixtures/sums_data.csv", base_hash: null, content: "kind,amount\na,1\n" },
        { path: "tests/fixtures/sums_expected.csv", base_hash: null, content: "kind,amount\na,1\n" },
      ],
    },
  });
});

test("a test whose rows differ is shown, and one that cannot run goes back to the model", async () => {
  const answer = (message: string) =>
    mocked(api.testRun).mockResolvedValue({
      data: { tests: [{ file: "tests/a.yaml", name: "sums", passed: false, message }] },
    });
  answer('DataFrames are different (value mismatch for column "amount")');
  const asked = { transform: "sum_up", tests: [draft] };
  expect(await toolRun("flow_tests_propose", asked, deskOf())).toMatchObject({ ran: [{ passed: false }] });
  expect(shown).toMatchObject([{ passed: false }]);

  shown = [];
  answer("Column amount not found");
  const short = { ...asked, tests: [{ ...draft, inputs: { data: [{ kind: "a" }] } }] };
  await expect(toolRun("flow_tests_propose", short, deskOf())).rejects.toThrow("It leaves out amount");
  expect(shown).toEqual([]);
});

test("whatever a text has talked the model into, a tool does no more than it may", async () => {
  const desk = deskOf({ editing: false });
  for (const [name, input] of [
    ["nodes_delete", { names: ["totals"] }],
    ["nodes_set", { yaml: "datasets: {}" }],
    ["checks_propose", { dataset: "totals", checks: [{ suggestion: 2, reason: "x" }] }],
    ["flow_tests_propose", { transform: "sum_up", tests: [draft] }],
  ] as const)
    await expect(toolRun(name, input, desk)).rejects.toThrow("only answer");
  await expect(toolRun("preview_create", { node: "orders" }, desk)).rejects.toThrow("Rows must not be sent");
  await expect(toolRun("run_create", {}, desk)).rejects.toThrow("no tool");
  expect(useFlowDocument.getState().files[PATH]).toBe(FLOW);
  expect([shown, vi.mocked(api.previewCreate).mock.calls]).toEqual([[], []]);
  // No tool builds or publishes, or takes files other than flow tests.
  expect(Object.keys(TOOLS).filter((name) => /run_create|publish|merge|commit|save/.test(name))).toEqual([]);
});
