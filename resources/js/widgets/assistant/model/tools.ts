import type { QueryClient } from "@tanstack/react-query";
import { z } from "zod";

import {
  checkOptions,
  type Files,
  graphDerive,
  nodeRename,
  nodesDelete,
  nodesSet,
  overridesOf,
  useFlowDocument,
} from "@/entities/flow";
import { connectionBrowse, connectionList, errorText, nodeGet, previewCreate } from "@/shared/api";
import { rowsRead } from "@/shared/lib/arrow";

/** What a tool works on. It is read when the tool runs, because the person goes on working meanwhile. */
export type Desk = {
  project: string;
  env: string;
  branch: string;
  /** The file of the flow that is open, or the one that new nodes go to. */
  flow: string;
  seesRows: boolean;
  client: QueryClient;
  /** Applies an edit, and remembers it as one of the answer. */
  edit: (change: (files: Files) => Files) => void;
  /** Asks the person whether code of the model may run. */
  allow: (codes: Code[]) => Promise<boolean>;
};

/** Python that the model wrote into a node. */
export type Code = { name: string; code: string };

type Tool<Input> = {
  input: z.ZodType<Input>;
  /** What it does, for the person who watches. */
  title: (input: Partial<Input>) => string;
  run: (input: Input, desk: Desk) => unknown;
};

const tool = <Input>(definition: Tool<Input>) => definition as Tool<unknown>;

const MOST = 20;
const listed = (names: string[] | undefined) => (names?.length ? names.join(", ") : "nodes");

function documentOf({ project, branch }: Desk) {
  const found = useFlowDocument.getState();
  if (found.key !== `${project}@${branch}`) throw new Error("The person has left this branch, so nothing was done");
  return found;
}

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

/** The code that is new after an edit. Every check runs it, so it needs a yes before it is in the flow. */
export function codesNew(before: Files, after: Files): Code[] {
  const old = graphDerive(before).byName;
  return graphDerive(after).nodes.flatMap(({ name, value }) =>
    typeof value.code === "string" && value.code !== old[name]?.value.code ? [{ name, code: value.code }] : [],
  );
}

const NodesSet = z.object({ yaml: z.string(), flow: z.string().default("") });

/** Models like to put code into a fence, also where only the code is asked for. */
const unfenced = (text: string) => text.replace(/^\s*```\w*\n/, "").replace(/\n```\s*$/, "");

/** The tools that run here. The server offers them to the model under these names, with a description of each. */
export const TOOLS: Record<string, Tool<unknown>> = {
  flow_get: tool({
    input: z.object({ flow: z.string().default("") }),
    title: ({ flow }) => (flow ? `Read ${flow}` : "Read the flow"),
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
    title: () => "Changed the flow",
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
    title: ({ names }) => `Deleted ${listed(names)}`,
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
    title: ({ name, to }) => `Renamed ${name ?? "a node"} to ${to ?? "…"}`,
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
    title: ({ name }) => `Looked at ${name ?? "a dataset"}`,
    run: async ({ name }, desk) => {
      const node = graphDerive(documentOf(desk).files).byName[name];
      if (node?.role !== "dataset") throw new Error(`There is no dataset ${name}`);
      const { problems, columns, ...rest } = await checked(desk, [name]);
      const own = problems.filter((item) => "node" in item && (item.node === name || item.node === node.writer?.name));
      const address = { path: { project: desk.project, node: name }, query: { env: desk.env } };
      // A dataset that nobody has built or saved yet has no statistics.
      const built = await nodeGet({ ...address, throwOnError: true }).catch(() => null);
      const statistics = built?.data.columns.map(
        ({ histogram: _, min, max, mean, std, q05, q25, median, q75, q95, ...item }) =>
          // The smallest and the largest value are values of single rows, such as a name or a salary.
          desk.seesRows ? { ...item, min, max, mean, std, q05, q25, median, q75, q95 } : item,
      );
      return { name, columns: columns?.[name] ?? {}, statistics: statistics ?? [], problems: own, ...rest };
    },
  }),
  preview_create: tool({
    input: z.object({ node: z.string(), rows: z.number().int().min(1).max(50).default(10) }),
    title: ({ node }) => `Previewed ${node ?? "rows"}`,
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
  connection_list: tool({
    input: z.object({}),
    title: () => "Looked at the connections",
    run: async (_, desk) => {
      const { data } = await connectionList({ path: { project: desk.project }, throwOnError: true });
      const named = data.connections.map(({ name, description, bindings }) => ({
        name,
        description,
        type: bindings[0]?.type ?? "",
      }));
      return { connections: [{ name: "project", description: "Uploaded files", type: "local" }, ...named] };
    },
  }),
  connection_browse: tool({
    input: z.object({ connection: z.string(), prefix: z.string().default("") }),
    title: ({ connection }) => `Looked into ${connection ?? "a connection"}`,
    run: async ({ connection, prefix }, desk) => {
      const { data } = await connectionBrowse({
        path: { project: desk.project, name: connection },
        query: { env: desk.env, prefix },
        throwOnError: true,
      });
      return { entries: data.entries.slice(0, 200).map(({ path, kind }) => ({ path, kind })) };
    },
  }),
};

/** What a tool did, in words. The server runs the ones that are not in the list. */
export function toolTitle(name: string, input: unknown): string {
  const given = (typeof input === "object" && input ? input : {}) as Record<string, unknown>;
  if (name === "schema_get") return `Read about ${Array.isArray(given.parts) ? given.parts.join(", ") : "the format"}`;
  return TOOLS[name]?.title(given) ?? name;
}
