import { type Files, type FlowGraph, type FlowNode, nodeSet, ordered } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

/** A dataset or a transform that lacks descriptions: its own, those of some columns, or both. */
export type Missing = { node: FlowNode; own: boolean; columns: string[] };
/** A text of the model for a dataset, a transform, or one column of a dataset. */
export type Proposal = { node: string; column: string; text: string };

type Schemas = Record<string, Record<string, string>>;

const described = (node: FlowNode) => (node.value.columns ?? {}) as Record<string, unknown>;

/** What has no description yet, in the order in which the data flows. */
export const missingIn = (graph: FlowGraph, schemas: Schemas, names: string[]): Missing[] =>
  ordered(graph)
    .filter((node) => names.includes(node.name) && !graph.broken[node.file])
    .map((node) => ({
      node,
      own: !textOf(node.value.description).trim(),
      columns:
        node.role === "dataset"
          ? Object.keys(schemas[node.name] ?? {}).filter((column) => !textOf(described(node)[column]).trim())
          : [],
    }))
    .filter(({ own, columns }) => own || columns.length > 0);

/** The nodes that a question is about: the ones that are named, or all of the open flow. */
export const namesIn = (graph: FlowGraph, flow: string, named: string[] = []): string[] =>
  named.length ? named : graph.nodes.filter((node) => !flow || node.file === flow).map((node) => node.name);

/** How many texts the person reads at once. */
const MOST = 40;

/** The first ones, as many as somebody can read in one go. */
export function partOf(missing: Missing[]): Missing[] {
  let texts = 0;
  return missing.filter(({ own, columns }, index) => {
    texts += Number(own) + columns.length;
    return index === 0 || texts <= MOST;
  });
}

/** The texts of the model that fit: for a node and a column that are there and have no description yet. */
export function proposalsOf(
  missing: Missing[],
  given: { node: string; description: string; columns: Record<string, string> }[],
): Proposal[] {
  return missing.flatMap(({ node: { name: node }, own, columns }) => {
    const texts = given.find((item) => item.node === node);
    return [
      { node, column: "", text: own ? (texts?.description ?? "").trim() : "" },
      ...columns.map((column) => ({ node, column, text: (texts?.columns[column] ?? "").trim() })),
    ].filter((item) => item.text);
  });
}

/** The files with the descriptions that the person took. */
export const describe = (files: Files, taken: Proposal[]): Files =>
  taken.reduce(
    (result, { node, column, text }) => nodeSet(result, node, column ? ["columns", column] : ["description"], text),
    files,
  );
