import { t } from "@lingui/core/macro";

import { type FlowGraph, type FlowNode, opKey, ordered, type Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";
import { opTitle } from "@/widgets/node-form";

import { type Known, stepOf, statusOf } from "./cards";

/** What nodes can be filtered by, besides a text. */
export const FILTERS = { failed: t`Failed`, stale: t`Stale`, disabled: t`Disabled`, warnings: t`Warnings` } as const;
export type Filter = keyof typeof FILTERS;

/** The filters in an address, such as `failed,stale`. */
export const filtersRead = (text: string | undefined): Filter[] =>
  (Object.keys(FILTERS) as Filter[]).filter((filter) => text?.split(",").includes(filter));

export type Wanted = { text: string; filters: Filter[] };
/** A node that was found, and where in it. */
export type Hit = { node: string; where: string };
export type Found = {
  /** Every node that fits. The others fade. */
  lit: Set<string>;
  /** What the arrows stop at, from the sources to the results. */
  hits: Hit[];
  /** How many more there are in the flows that are not shown. */
  elsewhere: number;
};

const FIELDS: Record<string, string> = { query: "SQL", code: t`Python code` };
const words = (name: string) => FIELDS[name] ?? t`the field ${name}`;
/** Names of other nodes, and what has a place of its own. */
const ELSEWHERE = new Set(["type", "inputs", "outputs", "description", "ops", "checks"]);

/** Every text in a setting, also the names in a mapping, which can be new columns. */
function textsIn(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(textsIn);
  if (typeof value === "object" && value !== null)
    return Object.entries(value).flatMap(([key, inner]) => [key, ...textsIn(inner)]);
  const text = textOf(value);
  return text ? [text] : [];
}

/** The texts of a node, each with where it stands. The first one that fits is what a hit names. */
function placesOf(node: FlowNode, columns: string[], code: string): { where: string; texts: string[] }[] {
  const list = (value: unknown) => (Array.isArray(value) ? (value as Value[]) : []);
  return [
    { where: "", texts: [node.name] },
    { where: t`its type`, texts: [node.type, node.kind] },
    { where: t`a column`, texts: columns },
    { where: t`its description`, texts: [textOf(node.value.description)] },
    ...list(node.value.ops).map((op, index) => ({
      where: t`step ${index + 1}, ${opTitle(op)}`,
      texts: [opKey(op), opTitle(op), ...textsIn(op[opKey(op)]), textOf(op.comment)],
    })),
    ...list(node.value.checks).map((check, index) => ({ where: t`check ${index + 1}`, texts: textsIn(check) })),
    ...Object.entries(node.value).flatMap(([name, value]) =>
      ELSEWHERE.has(name) ? [] : [{ where: words(name), texts: textsIn(value) }],
    ),
    { where: t`the code of ${textOf(node.value.function)}`, texts: [code] },
  ];
}

/** Whether a node is in one of the states that somebody looks for. */
function fits(node: FlowNode, filter: Filter, known: Known): boolean {
  const about = known.check?.diagnostics.filter((item) => item.node === node.name) ?? [];
  switch (filter) {
    case "failed":
      return statusOf(node, known).tone === "destructive" || about.some((item) => item.severity === "error");
    case "stale":
      return known.check?.steps[stepOf(node)]?.settled === false;
    case "disabled":
      return !node.enabled;
    case "warnings":
      return about.some((item) => item.severity === "warning") || known.states[node.name]?.check_status === "warned";
  }
}

type Input = {
  graph: FlowGraph;
  /** One flow file, or empty for all. */
  flow: string;
  known: Known;
  /** The source text of the functions that transforms run, by reference. */
  code: Record<string, string>;
  wanted: Wanted;
};

/** The nodes with a text somewhere in them that are in one of the states. Undefined when nobody searches. */
export function nodesFind({ graph, flow, known, code, wanted }: Input): Found | undefined {
  const typed = wanted.text.trim().toLowerCase();
  if (!typed && !wanted.filters.length) return undefined;
  const found = ordered(graph).flatMap((node): (Hit & { file: string })[] => {
    if (wanted.filters.length && !wanted.filters.some((filter) => fits(node, filter, known))) return [];
    if (!typed) return [{ node: node.name, where: "", file: node.file }];
    const columns = [
      ...(known.states[node.name]?.columns ?? []),
      ...Object.keys(known.check?.schemas[node.name] ?? {}),
    ];
    const place = placesOf(node, columns, code[textOf(node.value.function)] ?? "").find(({ texts }) =>
      texts.some((text) => text.toLowerCase().includes(typed)),
    );
    return place ? [{ node: node.name, where: place.where, file: node.file }] : [];
  });
  const names = new Set(found.map((hit) => hit.node));
  // A transform and what it writes have the same state, so the two are one stop.
  const stops = typed ? found : found.filter((hit) => !names.has(graph.byName[hit.node]?.writer?.name ?? ""));
  const here = stops.filter((hit) => !flow || hit.file === flow);
  return {
    lit: names,
    hits: here.map(({ node, where }) => ({ node, where })),
    elsewhere: stops.length - here.length,
  };
}

/** The part of a file that is one function: from its line to the next one that is not indented. */
export function functionText(source: string, line: number): string {
  const lines = source.split("\n").slice(line - 1);
  // The brackets of the arguments can end at the start of a line.
  const end = lines.findIndex((text, index) => index > 0 && /^[^\s)]/.test(text));
  return lines.slice(0, end < 0 ? undefined : end).join("\n");
}
