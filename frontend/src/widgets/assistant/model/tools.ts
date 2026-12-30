import { t } from "@lingui/core/macro";
import { z } from "zod";

import {
  checkOptions,
  type Files,
  graphDerive,
  nodeRename,
  nodesDelete,
  nodesSet,
  nodesCopy,
  overridesOf,
} from "@/entities/flow";
import { connectionBrowse, connectionList, errorText, nodeGet, previewCreate, sharedList } from "@/shared/api";
import { rowsRead } from "@/shared/lib/arrow";
import { textOf } from "@/shared/lib/text";

import { checksPropose, suggestionsRead } from "./check-drafts";
import { describe, missingIn, namesIn, partOf, type Proposal, proposalsOf } from "./descriptions";
import { type Code, type Desk, documentOf } from "./desk";
import { queryAnswer } from "./queries";
import { checksRead, logRead, planRead, runRead, runsRead, shownAs } from "./runs";
import { testsPropose, testsRead } from "./test-drafts";

type Tool<Input> = {
  input: z.ZodType<Input>;
  /** It changes something, or proposes to. */
  changes?: true;
  /** Its answer holds rows. */
  showsRows?: true;
  /** What it does, for the person who watches. */
  title: (input: Partial<Input>) => string;
  run: (input: Input, desk: Desk) => unknown;
};

const tool = <Input>(definition: Tool<Input>) => definition as Tool<unknown>;

const MOST = 20;
/** Characters of YAML that go along with a list of what has no description. */
const LONGEST = 20_000;
/** Text that another project has written, on one line and cut, so that it can't pass for the rules of this one. */
export const wordsOfOthers = (text: string) => {
  const line = text.split(/\s+/).filter(Boolean).join(" ");
  return line.length > 300 ? `${line.slice(0, 300)}…` : line;
};
const listed = (names: string[] | undefined) => (names?.length ? names.join(", ") : t`nodes`);

/** The problems of the flow as it is now, and the columns of some datasets. */
async function checked(desk: Desk, names: string[]) {
  const { base, files } = documentOf(desk);
  const graph = graphDerive(files);
  const broken = Object.entries(graph.broken).map(([file, { message, line }]) => ({ file, line, message }));
  const wanted = names.flatMap((name) => {
    const node = graph.byName[name];
    return node?.role === "transform" ? node.outputs.flatMap((slot) => slot.data || []) : [name];
  });
  try {
    const address = { path: { project: desk.project }, query: { env: desk.env } };
    const { diagnostics, schemas } = await desk.client.fetchQuery(checkOptions(address, overridesOf(base, files)));
    const problems = diagnostics.map(({ severity, message, file, line, node, field }) => ({
      severity,
      message,
      node,
      field,
      at: `${file}:${line}`,
    }));
    return {
      problems: [...broken, ...problems].slice(0, MOST),
      columns: Object.fromEntries(wanted.flatMap((name) => (schemas[name] ? [[name, schemas[name]]] : []))),
    };
  } catch (error) {
    return { problems: broken, unchecked: `The check could not run: ${errorText(error)}` };
  }
}

/** What is known about the columns of the last build. A dataset that nobody has built or saved yet has nothing. */
async function statisticsOf(desk: Desk, name: string) {
  const address = { path: { project: desk.project, node: name }, query: { env: desk.env } };
  const built = await nodeGet({ ...address, throwOnError: true }).catch(() => null);
  return (built?.data.columns ?? []).map(({ histogram: _, min, max, mean, std, q05, q25, median, q75, q95, ...item }) =>
    // The smallest and the largest value are values of single rows, such as a name or a salary.
    desk.seesRows ? { ...item, min, max, mean, std, q05, q25, median, q75, q95 } : item,
  );
}

type Statistics = { distinct: number | null; nulls: number; min?: unknown; max?: unknown };

/** A column in a few words, such as `Int64, 5000 different, 1 to 5000`. A list of many columns has to be short. */
export const briefOf = (type: string, known: Statistics | undefined): string =>
  [
    type,
    known?.distinct && `${known.distinct} different`,
    known?.nulls && `${known.nulls} missing`,
    known?.min !== undefined && known.min !== null && `${textOf(known.min)} to ${textOf(known.max)}`,
  ]
    .filter(Boolean)
    .join(", ");

/** The code that is new after an edit. Every check runs it, so it needs a yes before it is in the flow. */
export function codesNew(before: Files, after: Files): Code[] {
  const old = graphDerive(before).byName;
  return graphDerive(after).nodes.flatMap(({ name, value }) =>
    typeof value.code === "string" && value.code !== old[name]?.value.code ? [{ name, code: value.code }] : [],
  );
}

const Description = z.object({
  node: z.string(),
  description: z.string().default(""),
  columns: z.record(z.string(), z.string()).default({}),
});
const CheckDraft = z.object({
  suggestion: z.number().int(),
  reason: z.string(),
  check: z.record(z.string(), z.unknown()).default({}),
});
const Rows = z.record(z.string(), z.array(z.record(z.string(), z.unknown())));
const FlowTestDraft = z.object({ name: z.string(), protects: z.string(), inputs: Rows, expect: Rows });
const keyOf = ({ node, column }: Proposal) => `${node}.${column}`;

/** What has no description among some nodes, or in the open flow, with what the check knows about columns. */
async function undescribed(desk: Desk, nodes: string[]) {
  const { files, base } = documentOf(desk);
  const graph = graphDerive(files);
  const unknown = nodes.filter((name) => !graph.byName[name]);
  if (unknown.length) throw new Error(`There is no ${unknown.join(", ")}`);
  const address = { path: { project: desk.project }, query: { env: desk.env } };
  // Without a check, the columns are not known, but the datasets and transforms are.
  const checked = await desk.client.fetchQuery(checkOptions(address, overridesOf(base, files))).catch(() => null);
  const schemas = checked?.schemas ?? {};
  return { missing: missingIn(graph, schemas, namesIn(graph, desk.open, nodes)), graph, files, schemas };
}

const NodesSet = z.object({ yaml: z.string(), flow: z.string().default("") });

/** Models like to put code into a fence, also where only the code is asked for. */
const unfenced = (text: string) => text.replace(/^\s*```\w*\n/, "").replace(/\n```\s*$/, "");

/** The tools that run here. The server offers them to the model under these names, with a description of each. */
export const TOOLS: Record<string, Tool<unknown>> = {
  flow_get: tool({
    input: z.object({ flow: z.string().default("") }),
    title: ({ flow }) => (flow ? t`Read ${flow}` : t`Read the flow`),
    run: async ({ flow }, desk) => {
      const { files } = documentOf(desk);
      const file = flow || desk.flow;
      const { nodes, flows } = graphDerive(files);
      if (flow && files[flow] === undefined)
        throw new Error(`No file ${flow}. There are ${flows.map((item) => item.file).join(", ")}`);
      const wires = (slots: { port: string; data: string | undefined }[]) =>
        Object.fromEntries(slots.flatMap(({ port, data }) => (data ? [[port, data]] : [])));
      return {
        flows: flows.map((item) => item.file),
        nodes: nodes.map((node) => ({
          name: node.name,
          flow: node.file,
          ...(node.role === "dataset"
            ? { dataset: node.kind }
            : { transform: node.type, inputs: wires(node.inputs), outputs: wires(node.outputs) }),
        })),
        file,
        yaml: files[file] ?? "",
        problems: (await checked(desk, [])).problems,
      };
    },
  }),
  nodes_set: tool({
    input: NodesSet,
    changes: true,
    title: () => t`Changed the flow`,
    run: async ({ yaml, flow }, desk) => {
      if (flow && !/^flows\/[\w/-]+\.yaml$/.test(flow)) throw new Error("A flow is a file such as flows/name.yaml");
      const home = flow || desk.flow;
      const before = documentOf(desk).files;
      const { files, names } = nodesSet(before, home, unfenced(yaml));
      const codes = codesNew(before, files);
      if (codes.length && !(await desk.allow(codes)))
        throw new Error(
          "The person did not allow this Python code, so nothing was changed. Do it without code, or ask",
        );
      // Somebody may have edited the flow while the question was open.
      documentOf(desk);
      desk.edit((now) => (now === before ? files : nodesSet(now, home, unfenced(yaml)).files));
      return { set: names, ...(await checked(desk, names)) };
    },
  }),
  nodes_delete: tool({
    input: z.object({ names: z.array(z.string()).min(1) }),
    changes: true,
    title: ({ names }) => t`Deleted ${listed(names)}`,
    run: async ({ names }, desk) => {
      const { byName } = graphDerive(documentOf(desk).files);
      const unknown = names.filter((name) => !byName[name]);
      if (unknown.length) throw new Error(`There is no ${unknown.join(", ")}`);
      desk.edit((files) => nodesDelete(files, names));
      const left = graphDerive(documentOf(desk).files).byName;
      return { deleted: Object.keys(byName).filter((name) => !left[name]), ...(await checked(desk, [])) };
    },
  }),
  node_rename: tool({
    input: z.object({ name: z.string(), to: z.string() }),
    changes: true,
    title: ({ name, to }) => t`Renamed ${name ?? "…"} to ${to ?? "…"}`,
    run: async ({ name, to }, desk) => {
      const { byName } = graphDerive(documentOf(desk).files);
      if (!byName[name]) throw new Error(`There is no ${name}`);
      if (byName[to]) throw new Error(`${to} is taken`);
      if (!/^[a-z][a-z0-9_]*$/.test(to)) throw new Error("A name has lower-case letters, digits and _");
      desk.edit((files) => nodeRename(files, name, to));
      return { renamed: to, ...(await checked(desk, [to])) };
    },
  }),
  dataset_get: tool({
    input: z.object({ name: z.string() }),
    title: ({ name }) => (name ? t`Looked at ${name}` : t`Looked at a dataset`),
    run: async ({ name }, desk) => {
      const node = graphDerive(documentOf(desk).files).byName[name];
      if (node?.role !== "dataset") throw new Error(`There is no dataset ${name}`);
      const { problems, columns, ...rest } = await checked(desk, [name]);
      const own = problems.filter((item) => "node" in item && (item.node === name || item.node === node.writer?.name));
      return {
        name,
        columns: columns?.[name] ?? {},
        statistics: await statisticsOf(desk, name),
        problems: own,
        ...rest,
      };
    },
  }),
  preview_create: tool({
    input: z.object({ node: z.string(), rows: z.number().int().min(1).max(50).default(10) }),
    showsRows: true,
    title: ({ node }) => (node ? t`Previewed ${node}` : t`Previewed rows`),
    run: async ({ node, rows }, desk) => {
      const { base, files } = documentOf(desk);
      const found = await previewCreate({
        path: { project: desk.project },
        query: { env: desk.env },
        body: { node, rows, overrides: overridesOf(base, files) },
        parseAs: "blob",
        throwOnError: true,
      });
      const { grid } = await rowsRead(found);
      return { columns: grid.columns.map(({ name, type }) => `${name}: ${type}`), rows: grid.rows };
    },
  }),
  query_run: tool({
    input: z.object({ query: z.string().min(1), rows: z.number().int().min(1).max(50).default(20) }),
    title: () => t`Queried the data`,
    run: (given, desk) => queryAnswer(desk, given),
  }),
  connection_list: tool({
    input: z.object({}),
    title: () => t`Looked at the connections`,
    run: async (_, desk) => {
      const path = { project: desk.project };
      const [{ data }, others] = await Promise.all([
        connectionList({ path, throwOnError: true }),
        sharedList({ path, throwOnError: true }),
      ]);
      const shared = others.data.datasets.map(({ project, dataset, description }) => ({
        dataset: `${project}/${dataset}`,
        their_words: wordsOfOthers(description),
      }));
      const named = data.connections.map(({ name, description, bindings }) => ({
        name,
        description,
        type: bindings[0]?.type ?? "",
      }));
      return { connections: [{ name: "project", description: "Uploaded files", type: "local" }, ...named], shared };
    },
  }),
  connection_browse: tool({
    input: z.object({ connection: z.string(), prefix: z.string().default("") }),
    title: ({ connection }) => (connection ? t`Looked into ${connection}` : t`Looked into a connection`),
    run: async ({ connection, prefix }, desk) => {
      const { data } = await connectionBrowse({
        path: { project: desk.project, name: connection },
        query: { env: desk.env, prefix },
        throwOnError: true,
      });
      return { entries: data.entries.slice(0, 200).map(({ path, kind }) => ({ path, kind })) };
    },
  }),
  run_list: tool({
    input: z.object({
      branch: z.string().default(""),
      node: z.string().default(""),
      failed: z.boolean().default(false),
    }),
    title: ({ branch }) => (branch ? t`Looked at the builds of ${branch}` : t`Looked at the builds`),
    run: (given, desk) => runsRead(desk, given),
  }),
  run_get: tool({
    input: z.object({ run: z.string().min(6), branch: z.string().default("") }),
    title: ({ run }) => t`Looked at build ${run ? shownAs(run) : "…"}`,
    run: (given, desk) => runRead(desk, given),
  }),
  log_get: tool({
    input: z.object({ run: z.string().min(6), node: z.string(), branch: z.string().default("") }),
    showsRows: true,
    title: ({ node }) => (node ? t`Read the log of ${node}` : t`Read the log of a step`),
    run: (given, desk) => logRead(desk, given),
  }),
  plan_create: tool({
    input: z.object({ targets: z.array(z.string()).default([]), branch: z.string().default("") }),
    title: ({ targets }) => (targets?.length ? t`Planned a build of ${targets.join(", ")}` : t`Planned a build`),
    run: (given, desk) => planRead(desk, given),
  }),
  check_list: tool({
    input: z.object({ node: z.string().default(""), branch: z.string().default("") }),
    title: ({ node }) => (node ? t`Looked at the checks of ${node}` : t`Looked at the checks`),
    run: (given, desk) => checksRead(desk, given),
  }),
  descriptions_missing: tool({
    input: z.object({ nodes: z.array(z.string()).default([]) }),
    title: () => t`Looked for missing descriptions`,
    run: async ({ nodes }, desk) => {
      const { missing, graph, files, schemas } = await undescribed(desk, nodes);
      const part = partOf(missing);
      const names = part.map(({ node }) => node.name);
      // A dataset says little about itself. What writes it says how its columns come about.
      const makers = part.flatMap(({ node }) =>
        node.writer && !names.includes(node.writer.name) ? [node.writer.name] : [],
      );
      const definitions = nodesCopy(files, [...names, ...new Set(makers)]);
      const listed = await Promise.all(
        part.map(async ({ node, own, columns }) => {
          const known = node.role === "dataset" && columns.length ? await statisticsOf(desk, node.name) : [];
          return {
            node: node.name,
            is: node.role === "dataset" ? `a dataset (${node.kind})` : `a transform (${node.type})`,
            ...(node.writer && { written_by: node.writer.name }),
            needs_description: own,
            columns_to_describe: Object.fromEntries(
              columns.map((column) => [
                column,
                briefOf(
                  schemas[node.name]?.[column] ?? "",
                  known.find((item) => item.name === column),
                ),
              ]),
            ),
          };
        }),
      );
      const others = graph.nodes.flatMap(({ value }) => (value.description ? [textOf(value.description)] : []));
      return {
        missing: listed,
        definitions: definitions.slice(0, LONGEST),
        left_for_the_next_part: missing.length - part.length,
        style_of_others: others.slice(0, 5),
      };
    },
  }),
  descriptions_propose: tool({
    input: z.object({ descriptions: z.array(Description).min(1) }),
    changes: true,
    title: () => t`Proposed descriptions`,
    run: async ({ descriptions }, desk) => {
      const { missing } = await undescribed(
        desk,
        descriptions.map((item) => item.node),
      );
      const proposals = proposalsOf(missing, descriptions);
      if (!proposals.length)
        throw new Error("Nothing of this can be taken. Name nodes and columns as descriptions_missing lists them");
      const taken = await desk.review("descriptions", proposals);
      documentOf(desk);
      if (taken.length) desk.edit((files) => describe(files, taken));
      const written = new Map(proposals.map((item) => [keyOf(item), item.text]));
      const changed = taken.filter((item) => item.text !== written.get(keyOf(item)));
      return {
        taken: `${taken.length} of ${proposals.length} ${proposals.length === 1 ? "text" : "texts"}`,
        // How the person writes, for the next part.
        ...(changed.length && { changed_by_the_person: changed }),
      };
    },
  }),
  checks_suggested: tool({
    input: z.object({ dataset: z.string() }),
    title: ({ dataset }) =>
      dataset ? t`Looked for checks that fit ${dataset}` : t`Looked for checks that fit a dataset`,
    run: ({ dataset }, desk) => suggestionsRead(desk, dataset),
  }),
  checks_propose: tool({
    input: z.object({ dataset: z.string(), checks: z.array(CheckDraft).min(1) }),
    changes: true,
    title: ({ dataset }) => (dataset ? t`Proposed checks for ${dataset}` : t`Proposed checks for a dataset`),
    run: (given, desk) => checksPropose(desk, given),
  }),
  flow_tests_get: tool({
    input: z.object({ transform: z.string() }),
    title: ({ transform }) =>
      transform ? t`Looked at the flow tests of ${transform}` : t`Looked at the flow tests of a transform`,
    run: ({ transform }, desk) => testsRead(desk, transform),
  }),
  flow_tests_propose: tool({
    input: z.object({ transform: z.string(), tests: z.array(FlowTestDraft).min(1).max(5) }),
    changes: true,
    title: ({ transform }) =>
      transform ? t`Drafted flow tests for ${transform}` : t`Drafted flow tests for a transform`,
    run: (given, desk) => testsPropose(desk, given),
  }),
};

/**
 * Runs a tool. The server offers a model only what it may use, and this holds as well whatever a text in the project has
 * talked the model into.
 */
export async function toolRun(name: string, input: unknown, desk: Desk): Promise<unknown> {
  const found = TOOLS[name];
  if (!found) throw new Error(`There is no tool ${name}`);
  if (found.changes && !desk.editing) throw new Error("The person lets you only answer here, so nothing was changed");
  if (found.showsRows && !desk.seesRows) throw new Error("Rows must not be sent to this model");
  return found.run(found.input.parse(input), desk);
}

/** What a tool did, in words. The server runs the ones that are not in the list. */
export function toolTitle(name: string, input: unknown): string {
  const given = (typeof input === "object" && input ? input : {}) as Record<string, unknown>;
  if (name === "schema_get")
    return Array.isArray(given.parts) ? t`Read about ${given.parts.join(", ")}` : t`Read about the format`;
  return TOOLS[name]?.title(given) ?? name;
}
