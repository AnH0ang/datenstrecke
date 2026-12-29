import type { FlowGraph, FlowNode } from "@/entities/flow";
import { flowName, groupLabel, groupsAround, isSingle, reach, singleOp } from "@/entities/flow";
import { executionTone } from "@/entities/run";
import type { CheckRunOutput, Diagnostic, NodeState, RunGetOutput } from "@/shared/api";
import type { Tone } from "@/shared/kit";
import { ago, plural, rows } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { type CanvasCard, type CanvasEdge, type CanvasNote, cardShape } from "@/widgets/flow-canvas";
import { opSummary } from "@/widgets/node-form";

import type { Found } from "./find";
import type { Folded } from "./folds";

export const COLORS = {
  status: "Status",
  checks: "Check result",
  age: "Last build",
  rows: "Row count",
  pool: "Pool",
  connection: "Connection",
  changes: "Changes on the branch",
} as const;
export type Color = keyof typeof COLORS;

type Input = {
  graph: FlowGraph;
  /** One flow file, or empty for all. */
  flow: string;
  check: CheckRunOutput | undefined;
  states: Record<string, NodeState>;
  run: RunGetOutput | undefined;
  color: Color;
  /** What a search found. The rest fades. */
  found: Found | undefined;
  selected: string[];
  collapsed: string[];
  folded: Folded;
  changes: Record<string, string>;
};

type Status = { state: string; tone: Tone; reason: string };
export type Known = Pick<Input, "check" | "states" | "run">;

/** The step of a plan that brings a node up to date: the transform, or the read of a dataset that has none. */
export const stepOf = (node: FlowNode) => (node.role === "transform" ? node.name : (node.writer?.name ?? node.name));
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** A transform says how its last run went and whether it has to run again. */
function transformStatus(node: FlowNode, { check, states, run }: Known): Status {
  const execution = run?.nodes.find((item) => item.node === node.name);
  if (execution && !["reused", "inlined", "kept"].includes(execution.status)) {
    return {
      state: capital(execution.status),
      tone: executionTone(execution.status),
      reason: execution.error || execution.reason,
    };
  }
  if (!node.enabled)
    return { state: "Disabled", tone: "neutral", reason: "No build runs it. What it wrote before stays as it is" };
  const [step, state] = [check?.steps[node.name], states[node.name]];
  const took = state?.last_duration
    ? ` It took ${state.last_duration < 10 ? state.last_duration.toFixed(1) : Math.round(state.last_duration)} s`
    : "";
  if (!step) return { state: state?.last_status ? capital(state.last_status) : "", tone: "neutral", reason: "" };
  if (step.action === "inline")
    return {
      state: "Read through",
      tone: "neutral",
      reason: "What it writes keeps no snapshot. What reads that runs it",
    };
  if (step.action === "keep") return { state: "Held back", tone: "neutral", reason: capital(step.reason) };
  if (step.action === "build") {
    if (state?.last_status === "failed")
      return { state: "Failed", tone: "destructive", reason: `${state.last_error}. Now: ${step.reason}` };
    if (!state?.last_status) return { state: "Never run", tone: "neutral", reason: "Build what it writes to run it" };
    return { state: `Stale: ${step.reason}`, tone: "warning", reason: `It has to run again, because ${step.reason}` };
  }
  if (!step.settled) return { state: "Not published yet", tone: "warning", reason: step.reason };
  return { state: "Up to date", tone: "success", reason: `What it writes is current.${took}` };
}

/** A dataset says whether what it holds is current, and what its checks found. */
function dataStatus(node: FlowNode, { check, states, run }: Known): Status {
  const name = stepOf(node);
  const execution = run?.nodes.find((item) => item.node === name);
  if (execution && ["queued", "running", "waiting"].includes(execution.status)) {
    const words: Record<string, string> = { queued: "Queued", running: "Being written", waiting: "Waits for approval" };
    return { state: words[execution.status] ?? "", tone: executionTone(execution.status), reason: execution.reason };
  }
  const [step, state] = [check?.steps[name], states[node.name]];
  const built = state?.snapshot ? `Built ${ago(state.snapshot.built_at)}` : "";
  if (node.typed && node.value.stored !== true)
    return { state: "Typed in", tone: "neutral", reason: "Its rows stand in the flow, so there is nothing to build" };
  if (step?.action === "keep")
    return {
      state: built || "Never built",
      tone: "neutral",
      reason: step.reason === "disabled" ? `${name} is disabled, so this stays as it is` : capital(step.reason),
    };
  if (!node.writer && (step ? step.action === "inline" : !state?.snapshot))
    return {
      state: "Read in place",
      tone: "neutral",
      reason: "It is read from its connection each time and keeps no snapshot",
    };
  if (node.value.stored === false)
    return { state: "Read through", tone: "neutral", reason: "It keeps no snapshot. What reads it reads through it" };
  if (step?.action === "build") {
    if (!state?.snapshot) return { state: "Never built", tone: "neutral", reason: "Build it to see what it holds" };
    return { state: `Stale: ${step.reason}`, tone: "warning", reason: `Stale, because ${step.reason}. ${built}` };
  }
  if (step && !step.settled) {
    if (state?.check_status === "failed")
      return { state: "Check failed", tone: "destructive", reason: "A check failed, so the pointer did not move" };
    if (state?.check_status === "waiting")
      return { state: "Waits for approval", tone: "warning", reason: "A person has to approve the new snapshot" };
    return { state: "Not published yet", tone: "warning", reason: step.reason };
  }
  if (step) return { state: built || "Current", tone: "success", reason: `Current. ${built}` };
  if (state?.snapshot) return { state: built, tone: "neutral", reason: built };
  return { state: node.writer ? "Never built" : "Read in place", tone: "neutral", reason: "" };
}

/** One status with its reason. A running build comes first, then what is wrong, then what is stale. */
export const statusOf = (node: FlowNode, known: Known): Status =>
  node.role === "transform" ? transformStatus(node, known) : dataStatus(node, known);

/** The share of odd rows that a `train_anomalies` transform expects without a setting. */
const SHARE = 0.01;
/** How many clusters are looked for: a number, or a range of which the best one is kept. */
const clustersShow = (value: unknown): string =>
  Array.isArray(value) ? `${value.join(" to ")} clusters` : value === undefined ? "" : `${textOf(value)} clusters`;

/** How far a forecast looks ahead, such as `7 days`. Without a step of its own, the rows say how long one is. */
function aheadShow({ horizon, every }: FlowNode["value"]): string {
  const steps = Number(horizon) || 0;
  const [, number, word = "step"] = /^(?:(\d+)_)?(\w+?)s?$/.exec(textOf(every)) ?? [];
  return steps ? plural(steps * Number(number ?? 1), word) : "";
}

/** The second line of a card: one fact about what the node holds or does. */
function detailOf(node: FlowNode, state: NodeState | undefined): string {
  const { value, type } = node;
  if (node.role === "dataset") {
    if (state?.version) return `${node.kind} · version ${state.version}`;
    const metric = Object.entries(state?.metrics ?? {})[0];
    if (node.kind !== "table" && metric) return `${node.kind} · ${metric[0]} ${metric[1].toFixed(3)}`;
    if (node.typed) {
      const { rows: typed } = node.value.values as { rows?: unknown };
      return `${node.kind} · ${rows(Array.isArray(typed) ? typed.length : 0)}`;
    }
    if (node.foreign) return textOf(value.dataset) || "another project";
    if (node.external) {
      const { path } = (value.request ?? {}) as { path?: unknown };
      const place = textOf(value.path ?? value.table ?? path, "query");
      return [textOf(value.connection), place].filter(Boolean).join(" · ");
    }
    const count = state?.snapshot?.rows;
    return count === null || count === undefined ? node.kind : `${node.kind} · ${rows(count)}`;
  }
  const fact =
    type === "query"
      ? plural(Array.isArray(value.ops) ? value.ops.length : 0, "step")
      : type === "train"
        ? textOf(value.estimator).split(".").at(-1)
        : type === "train_auto"
          ? Array.isArray(value.algorithms) && value.algorithms.length
            ? plural(value.algorithms.length, "algorithm")
            : textOf(value.preset, "quick")
          : type === "split"
            ? Object.values((value.into as Record<string, number> | null) ?? {})
                .map((share) => `${Math.round(share * 100)}%`)
                .join(" · ")
            : type === "python" || type === "train_python"
              ? typeof value.code === "string"
                ? plural(value.code.trimEnd().split("\n").length, "line")
                : textOf(value.function).split(":").at(-1)
              : type === "train_clusters"
                ? clustersShow(value.clusters)
                : type === "train_anomalies"
                  ? `${Number(((Number(value.share) || SHARE) * 100).toPrecision(3))}% of the rows`
                  : type === "train_forecast" || type === "forecast"
                    ? aheadShow(value)
                    : isSingle(type)
                      ? opSummary(singleOp(node))
                      : "";
  return fact ? `${type} · ${textOf(fact)}` : type || "unknown type";
}

const CHECK_TONE: Record<string, { tone: Tone; label: string } | undefined> = {
  passed: { tone: "success", label: "checks" },
  warned: { tone: "warning", label: "checks" },
  failed: { tone: "destructive", label: "checks" },
  waiting: { tone: "warning", label: "approval" },
};
const CHART = [1, 2, 3, 4, 5].map((index) => `var(--chart-${index})`);
const CHECK_TINT: Record<string, string> = {
  passed: "var(--success)",
  warned: "var(--warning)",
  failed: "var(--destructive)",
  waiting: "var(--warning)",
};
const CHANGE_TINT: Record<string, string> = {
  added: "var(--success)",
  changed: "var(--warning)",
  removed: "var(--destructive)",
};

/** The colour of a card in a colour mode. What a mode says nothing about is grey. */
function tintOf(node: FlowNode, input: Input, legend: Map<string, string>): string | undefined {
  const state = input.states[node.name];
  const named = (value: string) => {
    if (!legend.has(value)) legend.set(value, CHART[legend.size % CHART.length] ?? "");
    return legend.get(value);
  };
  const data = node.role === "dataset";
  switch (input.color) {
    case "checks":
      return (data && CHECK_TINT[state?.check_status ?? ""]) || "var(--muted)";
    case "age": {
      if (!data || !state?.snapshot) return "var(--muted)";
      const days = (Date.now() - Date.parse(state.snapshot.built_at)) / 86_400_000;
      return named(days < 1 ? "last day" : days < 7 ? "last week" : days < 30 ? "last month" : "older");
    }
    case "rows": {
      const count = state?.snapshot?.rows;
      if (!data || count === null || count === undefined) return "var(--muted)";
      return named(
        count < 1000
          ? "under 1,000"
          : count < 100_000
            ? "under 100,000"
            : count < 10_000_000
              ? "under 10M"
              : "10M and more",
      );
    }
    case "pool":
      return data ? "var(--muted)" : named(textOf(node.value.pool, "default"));
    case "connection":
      if (node.foreign) return named(textOf(node.value.dataset).split("/")[0] ?? "");
      return node.external ? named(textOf(node.value.connection)) : "var(--muted)";
    case "changes":
      return CHANGE_TINT[input.changes[node.name] ?? ""] ?? "var(--muted)";
    default:
      return undefined;
  }
}

type Built = { cards: CanvasCard[]; edges: CanvasEdge[]; notes: CanvasNote[]; legend: [string, string][] };

/**
 * The frames around each node, from the outermost inwards: its groups on the page of a flow, and its flow on the page
 * of all of them.
 */
export const framesIn = (graph: FlowGraph, flow: string): Map<string, string[]> =>
  flow
    ? groupsAround(graph.nodes.filter((node) => node.file === flow))
    : new Map(graph.nodes.map((node) => [node.name, [flowName(node.file)]]));

export const groupsOf = (graph: FlowGraph, flow: string): string[] => [
  ...new Set([...framesIn(graph, flow).values()].flat()),
];
/** Everything in a group, also what is in the groups in it. */
export const membersOf = (graph: FlowGraph, flow: string, group: string): string[] =>
  [...framesIn(graph, flow)].flatMap(([name, groups]) => (groups.includes(group) ? [name] : []));

/** Everything the canvas draws, derived from the files and from what the server knows about them. */
export function cardsBuild(input: Input): Built {
  const { graph, flow, check, states, found, selected, collapsed, folded } = input;
  const inFlow = (node: FlowNode) => !flow || node.file === flow;
  const legend = new Map<string, string>();
  const errors = new Map<string, Diagnostic>();
  for (const item of check?.diagnostics ?? []) {
    if (item.node && item.severity === "error" && !errors.has(item.node)) errors.set(item.node, item);
  }
  // The selection lights up its lineage: everything it comes from and everything that comes from it.
  const focus = selected.length === 1 ? selected[0] : undefined;
  const lit = new Set(focus ? [focus, ...reach(graph, focus, "upstream"), ...reach(graph, focus, "downstream")] : []);
  // Somebody who steps through a search selects each hit, and the others have to stay in sight.
  const faded = (node: FlowNode) => (found ? !found.lit.has(node.name) : lit.size > 1 && !lit.has(node.name));
  const frames = framesIn(graph, flow);
  const groupsOf = (node: FlowNode) => frames.get(node.name) ?? [];
  /** The collapsed group that a node is in. The outermost one hides the others. */
  const closedOf = (node: FlowNode) => groupsOf(node).find((group) => collapsed.includes(group));
  const boxOf = (node: FlowNode) => {
    const group = closedOf(node);
    return group ? `box:${group}` : node.name;
  };
  const cards = new Map<string, CanvasCard>();
  for (const node of graph.nodes) {
    if (!inFlow(node) || folded.hidden.has(node.name)) continue;
    const groups = groupsOf(node);
    const group = closedOf(node);
    if (group) {
      const around = groups.slice(0, groups.indexOf(group));
      const members = graph.nodes.filter((other) => groupsOf(other).includes(group) && !folded.hidden.has(other.name));
      const steps = members.filter((member) => member.role === "transform");
      const tones = members.map((member) => (errors.has(member.name) ? "destructive" : statusOf(member, input).tone));
      const tone =
        (["destructive", "info", "warning", "success"] as const).find((item) => tones.includes(item)) ?? "neutral";
      const stale = tones.filter((item) => item === "warning").length;
      cards.set(`box:${group}`, {
        id: `box:${group}`,
        role: "dataset",
        title: groupLabel(group, around.at(-1)),
        type: "group",
        detail: plural(members.length, "node"),
        state: stale ? `${stale} need attention` : "Click to expand",
        tone,
        reason: members.map((member) => member.name).join(", "),
        look: "box",
        groups: around,
        disabled: steps.length > 0 && steps.every((member) => !member.enabled),
        dimmed: found !== undefined && members.every(faded),
      });
      continue;
    }
    const error = errors.get(node.name);
    cards.set(node.name, {
      id: node.name,
      title: node.name,
      ...cardShape(node, graph),
      detail: detailOf(node, states[node.name]),
      ...statusOf(node, input),
      checks: CHECK_TONE[states[node.name]?.check_status ?? "none"],
      place: node.external ? textOf(node.value.connection ?? node.value.dataset) : undefined,
      hollow: node.role === "dataset" && node.value.stored === false,
      disabled: !node.enabled,
      folded: folded.counts[node.name],
      groups,
      dimmed: faded(node),
      error: error ? `${error.field ? `${error.field}: ` : ""}${error.message}` : undefined,
      tint: tintOf(node, input, legend),
    });
  }

  const edges = new Map<string, CanvasEdge>();
  for (const edge of graph.edges) {
    const [source, target] = [graph.byName[edge.source], graph.byName[edge.target]];
    if (!source || !target || !(inFlow(source) || inFlow(target))) continue;
    if (folded.hidden.has(source.name) || folded.hidden.has(target.name)) continue;
    // A node of another flow is a dashed stub that leads to its flow.
    for (const other of [source, target]) {
      if (inFlow(other) || cards.has(other.name)) continue;
      cards.set(other.name, {
        id: other.name,
        title: other.name,
        role: other.role,
        type: other.role === "dataset" ? other.kind || "table" : other.type,
        detail: `in ${flowName(other.file)}`,
        state: "In another flow",
        tone: "neutral",
        reason: `Opens ${other.file}`,
        look: "stub",
        folded: folded.counts[other.name],
        dimmed: faded(other),
      });
    }
    const [from, to] = [inFlow(source) ? boxOf(source) : source.name, inFlow(target) ? boxOf(target) : target.name];
    if (from === to) continue;
    const transform = edge.side === "in" ? target : source;
    const data = edge.side === "in" ? source : target;
    const execution = input.run?.nodes.find((item) => item.node === transform.name);
    edges.set(`${from}>${to}:${edge.port}`, {
      source: from,
      target: to,
      port: edge.port,
      side: edge.side,
      kind: data.kind,
      active: execution?.status === "running",
    });
  }
  const notes = graph.notes.flatMap((note): CanvasNote[] => {
    if (flow && note.file !== flow) return [];
    const about = graph.byName[note.near];
    // A note leaves together with the node that it is about, or with its flow.
    if (about && folded.hidden.has(about.name)) return [];
    if (flow ? about && closedOf(about) : collapsed.includes(flowName(note.file))) return [];
    const { id, text, color } = note;
    const card = about && cards.get(about.name);
    // One that is about nothing in particular stands outside of every frame.
    return [{ id, text, color, about: card?.id, groups: card?.groups }];
  });
  return { cards: [...cards.values()], edges: [...edges.values()], notes, legend: [...legend] };
}
