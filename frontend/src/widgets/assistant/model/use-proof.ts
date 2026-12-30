import { t } from "@lingui/core/macro";
import { type QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";

import { comparisonOptions } from "@/entities/comparison";
import { useEnvironment } from "@/entities/environment";
import { graphDerive } from "@/entities/flow";
import { isActive, runFetching } from "@/entities/run";
import { useAllowed } from "@/entities/session";
import {
  dataChangeList,
  errorText,
  flowFileListOptions,
  type RunGetOutput,
  runGetOptions,
  testRun,
} from "@/shared/api";

import { type Answer, type Findings, isOver, type Proof, proofOf, reached } from "./proof";
import { type Try, useTries } from "./tries";

/** An answer, or in words why there is none. What cannot be asked is a gap in the proof, and no reason to have none. */
async function answered<Data>(blocked: string | undefined, ask: () => Promise<Data>): Promise<Answer<Data>> {
  if (blocked) return { problem: blocked };
  try {
    return { data: await ask() };
  } catch (error) {
    return { problem: errorText(error) };
  }
}

const NOTHING: string[] = [];

type Place = { client: QueryClient; project: string; env: string };

/** Asks for the flow tests of a commit, and compares some datasets of the branch with those of `prod`. */
async function findingsRead(
  { client, project, env }: Place,
  commit: string,
  touched: Set<string>,
  blocked: { tests: string | undefined; changes: string | undefined },
): Promise<Findings> {
  const address = { path: { project }, query: { env }, throwOnError: true as const };
  const testing = answered(
    blocked.tests,
    async () => (await testRun({ ...address, query: { env, ref: commit } })).data.tests,
  );
  const changes = await answered(blocked.changes, async () =>
    (await dataChangeList(address)).data.changes.filter((change) => touched.has(change.node)),
  );
  const comparisons: Findings["comparisons"] = {};
  // One after the other, because each of them can read two large tables.
  for (const { node, before, after } of "data" in changes ? changes.data : []) {
    if (!before) continue;
    const compared = {
      project,
      env,
      node,
      before: { ...before, environment: "prod" },
      after: { ...after, environment: env },
    };
    comparisons[node] = await answered(undefined, () => client.fetchQuery(comparisonOptions(compared)));
  }
  return { tests: await testing, changes, comparisons };
}

export type Progress = {
  run: RunGetOutput | undefined;
  /** Undefined until there is something to say. */
  proof: Proof | undefined;
  error: unknown;
};

/** Follows the build of a try, and says what came out. Once that is final, it is kept and nothing is asked again. */
export function useProof(key: string, tried: Try | undefined): Progress {
  const { project, path } = useEnvironment();
  const { env = "", commit = "", run: id = "", nodes = NOTHING, proof: kept } = tried ?? {};
  // A chat goes on when somebody changes the branch, and the try stays one of its own branch.
  const [here, prod] = [useAllowed(project, env), useAllowed(project, "prod")];
  const client = useQueryClient();
  const change = useTries((state) => state.change);
  const open = tried !== undefined && !kept;
  const run = useQuery({
    ...runGetOptions({ path: { ...path, run: id }, query: { env } }),
    enabled: open && id !== "",
    refetchInterval: ({ state }) => runFetching(state.data?.status),
  });
  const over = id === "" || isOver(run.data);
  const files = useQuery({ ...flowFileListOptions({ path, query: { ref: commit } }), enabled: open });
  const graph = useMemo(
    () => files.data && graphDerive(Object.fromEntries(files.data.files.map((file) => [file.path, file.content]))),
    [files.data],
  );
  const blocked = {
    tests: here("flow:run"),
    changes: here("dataset:read") ?? (prod("dataset:read") ? t`${prod("dataset:read") ?? ""} in prod` : undefined),
  };
  const findings = useQuery({
    // A build that went on after an approval has more to compare.
    queryKey: [
      "try",
      project,
      env,
      commit,
      id,
      run.data?.status,
      run.data?.nodes.filter((item) => item.finished_at).length,
    ],
    queryFn: () =>
      findingsRead({ client, project, env }, commit, graph ? reached(graph, nodes) : new Set<string>(), blocked),
    enabled: open && over && graph !== undefined,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  const proof = useMemo(() => {
    if (kept) return kept;
    return over && graph && findings.data ? proofOf(graph, nodes, run.data, findings.data) : undefined;
  }, [kept, over, graph, findings.data, run.data, nodes]);
  const final = proof && !kept && !isActive(run.data?.status);
  useEffect(() => {
    if (final) change(key, { proof });
  }, [final, proof, key, change]);
  return { run: run.data, proof, error: run.error ?? files.error ?? findings.error };
}
