import { QueryClient } from "@tanstack/react-query";
import { beforeEach, expect, test, vi } from "vitest";

import { useFlowDocument } from "@/entities/flow";
import * as api from "@/shared/api";

import { nodesTouched, tryStart, unsavedIn, useTries } from "./tries";

vi.mock("@/shared/api", async (load) => ({
  ...(await load<typeof api>()),
  commitCreate: vi.fn(),
  runCreate: vi.fn(),
}));

const PATH = "flows/a.yaml";
const FLOW = `datasets:
  orders: {connection: files, path: orders.parquet}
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
    ops: [{filter: "day >= \${params.start}"}]
`;
const EDITED = FLOW.replace("limit: 5", "limit: 6");
const place = { client: new QueryClient(), project: "shop", env: "work", branch: "work" };
const commit = vi.mocked(api.commitCreate as (options: unknown) => Promise<unknown>);
const build = vi.mocked(api.runCreate as (options: unknown) => Promise<unknown>);

beforeEach(() => {
  vi.clearAllMocks();
  const store = new Map<string, string>();
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => void store.set(key, value),
    removeItem: (key: string) => void store.delete(key),
  });
  useTries.setState({ tries: {} });
  useFlowDocument.getState().open("shop@work", "c0", [{ path: PATH, hash: "h0", content: FLOW }]);
  commit.mockImplementation((options) => {
    const { files } = (options as { body: { files: { path: string; content: string }[] } }).body;
    return Promise.resolve({ data: { commit: "c1", files: files.map((file) => ({ ...file, hash: "h1" })) } });
  });
  build.mockResolvedValue({ data: { id: "run-1", commit: "c1" } });
});

test("a click saves once and builds only what changed, with what comes from it", async () => {
  useFlowDocument.getState().edit(() => ({ [PATH]: EDITED }));
  await tryStart(place, "chat/0", { [PATH]: FLOW });
  expect(commit).toHaveBeenCalledOnce();
  expect(commit.mock.calls[0]?.[0]).toMatchObject({
    body: { branch: "work", message: "Try sum_up", files: [{ path: PATH, content: EDITED, base_hash: "h0" }] },
  });
  expect(build).toHaveBeenCalledOnce();
  expect(build.mock.calls[0]?.[0]).toMatchObject({ query: { env: "work" }, body: { targets: ["sum_up+"] } });
  expect(useTries.getState().tries["chat/0"]).toEqual({
    project: "shop",
    env: "work",
    commit: "c1",
    run: "run-1",
    nodes: ["sum_up"],
  });
  expect(unsavedIn(useFlowDocument.getState().base, useFlowDocument.getState().files)).toEqual([]);
});

test("what somebody has saved already is only built", async () => {
  useFlowDocument.getState().open("shop@work", "c5", [{ path: PATH, hash: "h5", content: EDITED }]);
  await tryStart(place, "chat/0", { [PATH]: FLOW });
  expect(commit).not.toHaveBeenCalled();
  expect(build.mock.calls[0]?.[0]).toMatchObject({ body: { targets: ["sum_up+"] } });
});

test("nothing is built when only something was deleted, because no target would mean everything", async () => {
  const without = FLOW.slice(0, FLOW.indexOf("  report:"));
  useFlowDocument.getState().edit(() => ({ [PATH]: without }));
  const tried = await tryStart(place, "chat/0", undefined);
  expect(commit).toHaveBeenCalledOnce();
  expect(build).not.toHaveBeenCalled();
  expect(tried).toEqual({ project: "shop", env: "work", commit: "c1", run: "", nodes: [] });
});

test("nothing is tried on main, and a newer version of somebody else builds nothing", async () => {
  await expect(tryStart({ ...place, env: "prod", branch: "main" }, "chat/0", undefined)).rejects.toThrow("main");
  useFlowDocument.getState().edit(() => ({ [PATH]: EDITED }));
  await expect(tryStart({ ...place, branch: "other" }, "chat/0", undefined)).rejects.toThrow("Another branch");
  commit.mockRejectedValue({ errors: [{ code: "stale_file", detail: "newer", attr: null }] });
  await expect(tryStart(place, "chat/0", undefined)).rejects.toMatchObject({ errors: [{ code: "stale_file" }] });
  expect(build).not.toHaveBeenCalled();
  expect(useFlowDocument.getState().files[PATH]).toBe(EDITED);
  expect(useTries.getState().tries).toEqual({});
});

test("what is typed while the server saves stays an edit", async () => {
  useFlowDocument.getState().edit(() => ({ [PATH]: EDITED }));
  const saving = tryStart(place, "chat/0", undefined);
  const later = EDITED.replace("limit: 6", "limit: 7");
  useFlowDocument.getState().edit(() => ({ [PATH]: later }));
  await saving;
  const { base, files } = useFlowDocument.getState();
  expect([base[PATH]?.content, files[PATH]]).toEqual([EDITED, later]);
});

test("another value for a parameter changes what names it, and no model that waits to be asked", () => {
  const model = `${FLOW}  learn:
    type: train
    inputs: {data: out}
    outputs: {model: m}
    target: "\${params.start}"
`;
  const before = { "datenstrecke.yaml": "params: {start: 1}\n", [PATH]: model };
  const after = { ...before, "datenstrecke.yaml": "params: {start: 2}\n" };
  expect(nodesTouched(before, before)).toEqual([]);
  expect(nodesTouched(before, after)).toEqual(["report"]);
});
