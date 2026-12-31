/** One column up and down the graph, across transforms and flows. */

import { t } from "@lingui/core/macro";

import type { Known } from "./carry";
import { checksNaming, type Followed, type Place, type Spot, transformFollow, WHOLE } from "./follow";
import type { FlowGraph, FlowNode } from "./graph";
import type { Trace } from "./select";

/** A column that the chosen one comes from or goes into. */
export type Hop = Spot & {
  trace: Trace;
  /** The transform between it and the next column on the way to the chosen one. */
  via: string;
  places: Place[];
};
/** A transform or a dataset with a check that names the column, or one that was computed from it. */
export type Use = Spot & { node: string; places: Place[] };
/** Where the way ends, because nobody can tell from here how it goes on. */
export type Gap = { node: string; message: string };
export type ColumnLineage = {
  before: Hop[];
  after: Hop[];
  uses: Use[];
  gapsBefore: Gap[];
  gapsAfter: Gap[];
  /** The datasets between which the column goes, from the one that is read to the one that is written. */
  links: [source: string, target: string][];
};

export const spotKey = ({ dataset, column }: Spot) => `${dataset}\n${column}`;

/** The transforms that read a dataset, each with the port that it uses. */
export const readersOf = (graph: FlowGraph, dataset: string): { node: FlowNode; port: string }[] =>
  graph.edges
    .filter((edge) => edge.side === "in" && edge.source === dataset)
    .flatMap((edge) => {
      const node = graph.byName[edge.target];
      return node ? [{ node, port: edge.port }] : [];
    });

/** What a transform leaves in its datasets of one column. */
export const resultsOf = (node: FlowNode, followed: Followed): (Spot & { trace: Trace })[] =>
  node.outputs.flatMap((slot) =>
    [...(followed.outputs.get(slot.port) ?? [])].map(([column, trace]) => ({ dataset: slot.data, column, trace })),
  );

const joined = (first: Trace, second: Trace): Trace => (first === "same" && second === "same" ? "same" : "made");

/** The columns that the ones of a transform are made of, by output column. */
type Parents = { spots: Map<string, (Spot & { trace: Trace; places: Place[] })[]>; gaps: string[] };

function parentsOf(graph: FlowGraph, node: FlowNode, known: Known): Parents {
  const found: Parents = { spots: new Map(), gaps: [] };
  for (const slot of node.inputs) {
    const dataset = graph.byName[slot.data];
    if (!dataset) continue;
    const schema = known.schemas[slot.data];
    if (dataset.kind === "table" && !schema)
      found.gaps.push(t`The columns of ${slot.data} are only known after a build`);
    for (const column of dataset.kind === "table" ? Object.keys(schema ?? {}) : [WHOLE]) {
      const followed = transformFollow(graph, node, slot.port, column, known);
      if (followed.unknown && !found.gaps.includes(followed.unknown)) found.gaps.push(followed.unknown);
      for (const { trace, ...to } of resultsOf(node, followed)) {
        const all = found.spots.get(spotKey(to)) ?? [];
        // The same table can go into two inputs.
        if (!all.some((item) => item.dataset === slot.data && item.column === column))
          all.push({ dataset: slot.data, column, trace, places: followed.places });
        found.spots.set(spotKey(to), all);
      }
    }
  }
  return found;
}

/** The nearest columns that a column comes from. */
export function columnParents(graph: FlowGraph, { dataset, column }: Spot, known: Known): Spot[] {
  const writer = graph.byName[graph.byName[dataset]?.writer?.name ?? ""];
  return writer ? (parentsOf(graph, writer, known).spots.get(spotKey({ dataset, column })) ?? []) : [];
}

/** Everything that a column comes from, everything that comes from it, and what uses it on the way. */
export function columnLineage(graph: FlowGraph, start: Spot, known: Known): ColumnLineage {
  const [before, after] = [lineageBefore(graph, start, known), lineageAfter(graph, start, known)];
  return { ...before, ...after, links: [...before.links, ...after.links] };
}

function lineageBefore(
  graph: FlowGraph,
  start: Spot,
  known: Known,
): Pick<ColumnLineage, "before" | "gapsBefore" | "links"> {
  const [before, gaps] = [new Map<string, Hop>(), new Map<string, Gap>()];
  const links: ColumnLineage["links"] = [];
  const parents = new Map<string, Parents>();
  const pending: (Spot & { trace: Trace })[] = [{ ...start, trace: "same" }];
  for (let spot = pending.shift(); spot; spot = pending.shift()) {
    const writer = graph.byName[graph.byName[spot.dataset]?.writer?.name ?? ""];
    if (!writer) continue;
    if (!parents.has(writer.name)) parents.set(writer.name, parentsOf(graph, writer, known));
    const { spots, gaps: open } = parents.get(writer.name)!;
    const found = spots.get(spotKey(spot)) ?? [];
    // A column without any other behind it can be a count, which is no gap.
    for (const message of open) gaps.set(`${writer.name}\n${message}`, { node: writer.name, message });
    for (const { trace, places, ...from } of found) {
      links.push([from.dataset, spot.dataset]);
      const [key, whole] = [spotKey(from), joined(spot.trace, trace)];
      const old = before.get(key);
      if (old && (old.trace === "same" || whole === "made")) continue;
      before.set(key, { ...from, trace: whole, via: writer.name, places });
      pending.push({ ...from, trace: whole });
    }
  }
  return { before: [...before.values()], gapsBefore: [...gaps.values()], links };
}

function lineageAfter(
  graph: FlowGraph,
  start: Spot,
  known: Known,
): Pick<ColumnLineage, "after" | "uses" | "gapsAfter" | "links"> {
  const [after, gaps, uses] = [new Map<string, Hop>(), new Map<string, Gap>(), new Map<string, Use>()];
  const links: ColumnLineage["links"] = [];
  const pending: (Spot & { trace: Trace })[] = [{ ...start, trace: "same" }];
  for (let spot = pending.shift(); spot; spot = pending.shift()) {
    const { dataset, column } = spot;
    for (const { node, places } of column === WHOLE ? [] : checksNaming(graph, spot))
      uses.set(`${node}\n${spotKey(spot)}`, { node, dataset, column, places });
    for (const { node, port } of readersOf(graph, spot.dataset)) {
      const followed = transformFollow(graph, node, port, spot.column, known);
      if (followed.places.length)
        uses.set(`${node.name}\n${spotKey(spot)}`, { node: node.name, dataset, column, places: followed.places });
      if (followed.unknown) gaps.set(node.name, { node: node.name, message: followed.unknown });
      for (const { trace, ...to } of resultsOf(node, followed)) {
        links.push([spot.dataset, to.dataset]);
        const [key, whole] = [spotKey(to), joined(spot.trace, trace)];
        const old = after.get(key);
        if (old && (old.trace === "same" || whole === "made")) continue;
        after.set(key, { ...to, trace: whole, via: node.name, places: followed.places });
        pending.push({ ...to, trace: whole });
      }
    }
  }
  return { after: [...after.values()], uses: [...uses.values()], gapsAfter: [...gaps.values()], links };
}
