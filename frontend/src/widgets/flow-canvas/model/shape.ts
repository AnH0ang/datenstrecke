import { type FlowGraph, type FlowNode, isReadable } from "@/entities/flow";

import type { CanvasCard, CanvasEdge } from "./types";

type Shape = Pick<CanvasCard, "role" | "type" | "inputs" | "outputs" | "more" | "written" | "closed">;

/** What makes a card a dataset or a transform: its role, its icon, and for a transform its ports. */
export function cardShape(node: FlowNode, graph: FlowGraph): Shape {
  if (node.role === "dataset")
    return {
      role: "dataset",
      type: node.kind || "table",
      written: node.writer !== undefined,
      closed: !isReadable(node),
    };
  const wired = (data: string) => graph.byName[data]?.role === "dataset";
  return {
    role: "transform",
    type: node.type,
    inputs: node.inputs.map((slot) => ({
      port: slot.port,
      kind: slot.kind,
      wired: wired(slot.data),
      required: slot.required,
    })),
    outputs: node.outputs.map((slot) => ({
      port: slot.port,
      kind: slot.kind,
      wired: wired(slot.data),
      required: true,
    })),
    more: node.more !== null,
  };
}

/** The wires of a graph, each with what it carries. */
export const cardEdges = (graph: FlowGraph): CanvasEdge[] =>
  graph.edges.map((edge) => ({
    ...edge,
    kind: graph.byName[edge.side === "in" ? edge.source : edge.target]?.kind || "table",
  }));

/**
 * A transform whose ports are not known, as a run or a lineage shows it: one way in and one way out.
 * Every wire to or from it uses the port `data`.
 */
export const PLAIN_PORTS: Pick<CanvasCard, "inputs" | "outputs"> = {
  inputs: [{ port: "data", kind: null, wired: true, required: false }],
  outputs: [{ port: "data", kind: null, wired: true, required: false }],
};
