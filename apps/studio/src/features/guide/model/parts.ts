import type { NodeState } from "@/shared/api";

/** What the guide shows in a project: the parts of the churn example, or else the first ones that there are. */
export type Subjects = Partial<Record<"dataset" | "flow" | "model" | "report", string | undefined>>;

/** What of it has data to show. */
export type Built = Record<"dataset" | "model" | "report", boolean>;

type Node = Pick<NodeState, "node" | "role" | "kind" | "transform" | "flow" | "snapshot">;

export function subjectsOf(nodes: Node[], reports: { name: string }[]): Subjects {
  const { table, model } = shownOf(nodes);
  return { dataset: table?.node, flow: table?.flow, model: model?.node, report: reports[0]?.name };
}

/** The datasets of a build come one after the other. A report can read any of them, so it waits for the last one. */
export function builtOf(nodes: Node[], building: boolean): Built {
  const { table, model } = shownOf(nodes);
  return {
    dataset: Boolean(table?.snapshot),
    model: Boolean(model?.snapshot),
    report: !building && nodes.some(({ snapshot }) => snapshot),
  };
}

function shownOf(nodes: Node[]) {
  const datasets = nodes.filter(({ role }) => role === "dataset");
  const tables = datasets.filter(({ kind, transform }) => kind === "table" && transform);
  return {
    table: tables.find(({ node }) => node === "features") ?? tables[0],
    model: datasets.find(({ kind }) => kind === "model"),
  };
}
