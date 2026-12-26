import type { FlowGraph, FlowNode } from "@/entities/flow";
import { flowName, reach } from "@/entities/flow";
import { executionTone } from "@/entities/run";
import type { CheckRunOutput, Diagnostic, NodeState, RunGetOutput } from "@/shared/api";
import type { Tone } from "@/shared/kit";
import { ago, plural, rows } from "@/shared/lib/format";
import type { CanvasCard, CanvasEdge } from "@/widgets/flow-canvas";
import { textOf } from "@/shared/lib/text";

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
  filter: string;
  selected: string[];
  collapsed: string[];
  changes: Record<string, string>;
};

type Status = { state: string; tone: Tone; reason: string };

/** One status with its reason. A running build comes first, then what is wrong, then what is stale. */
export function statusOf(name: string, node: FlowNode, input: Pick<Input, "check" | "states" | "run">): Status {
  const execution = input.run?.nodes.find((item) => item.node === name);
  if (execution && !["reused", "inlined", "kept"].includes(execution.status)) {
    return {
      state: execution.status,
      tone: executionTone(execution.status),
      reason: execution.error || execution.reason,
    };
  }
  const step = input.check?.steps[name];
  const state = input.states[name];
  const built = state?.snapshot ? `Built ${ago(state.snapshot.built_at)}` : "";
  if (step?.action === "inline")
    return { state: "Read in place", tone: "neutral", reason: "It writes no snapshot. Its consumers read through it" };
  if (step?.action === "build") {
    if (state?.last_status === "failed")
      return { state: "Failed", tone: "destructive", reason: `${state.last_error}. Now: ${step.reason}` };
    if (!state?.snapshot) return { state: "Never built", tone: "neutral", reason: "Build it to see its data" };
    return { state: `Stale: ${step.reason}`, tone: "warning", reason: `Stale, because ${step.reason}. ${built}` };
  }
  if (step && !step.settled) {
    if (state?.check_status === "failed")
      return {
        state: "Check failed",
        tone: "destructive",
        reason: state.last_error || "A check failed, so the pointer did not move",
      };
    if (state?.check_status === "waiting")
      return { state: "Waits for approval", tone: "warning", reason: "A person has to approve the new snapshot" };
    return { state: "Not published yet", tone: "warning", reason: step.reason };
  }
  if (step) return { state: built || "Current", tone: "success", reason: `Current. ${built}` };
  if (state?.snapshot) return { state: built, tone: "neutral", reason: built };
  return { state: node.type === "source" ? "Read in place" : "Never built", tone: "neutral", reason: "" };
}

function detailOf(node: FlowNode, state: NodeState | undefined): string {
  const { value, type } = node;
  if (state?.version) return `${type} · version ${state.version}`;
  const metric = Object.entries(state?.metrics ?? {})[0];
  if (type === "evaluate" && metric) return `${type} · ${metric[0]} ${metric[1].toFixed(3)}`;
  if (state?.snapshot?.rows !== null && state?.snapshot?.rows !== undefined)
    return `${type} · ${rows(state.snapshot.rows)}`;
  const fact =
    type === "source" || type === "sink"
      ? value.connection
      : type === "query"
        ? plural(Array.isArray(value.ops) ? value.ops.length : 0, "step")
        : type === "train"
          ? textOf(value.estimator).split(".").at(-1)
          : type === "split"
            ? Object.entries((value.into as Record<string, number> | null) ?? {})
                .map(([part, share]) => `${part} ${Math.round(share * 100)}%`)
                .join(" · ")
            : type === "python"
              ? textOf(value.function).split(":").at(-1)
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

function tintOf(node: FlowNode, input: Input, legend: Map<string, string>): string | undefined {
  const state = input.states[node.name];
  const named = (value: string) => {
    if (!legend.has(value)) legend.set(value, CHART[legend.size % CHART.length] ?? "");
    return legend.get(value);
  };
  switch (input.color) {
    case "checks":
      return CHECK_TINT[state?.check_status ?? ""] ?? "var(--border)";
    case "age": {
      if (!state?.snapshot) return "var(--border)";
      const days = (Date.now() - Date.parse(state.snapshot.built_at)) / 86_400_000;
      return named(days < 1 ? "last day" : days < 7 ? "last week" : days < 30 ? "last month" : "older");
    }
    case "rows": {
      const count = state?.snapshot?.rows;
      if (count === null || count === undefined) return "var(--border)";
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
      return named(textOf(node.value.pool, "default"));
    case "connection":
      return node.value.connection ? named(textOf(node.value.connection)) : "var(--border)";
    case "changes":
      return CHANGE_TINT[input.changes[node.name] ?? ""] ?? "var(--border)";
    default:
      return undefined;
  }
}

/** Everything the canvas draws, derived from the files and from what the server knows about them. */
export function cardsBuild(input: Input): { cards: CanvasCard[]; edges: CanvasEdge[]; legend: [string, string][] } {
  const { graph, flow, check, states, filter, selected, collapsed } = input;
  const inFlow = (node: FlowNode) => !flow || node.file === flow;
  const legend = new Map<string, string>();
  const errors = new Map<string, Diagnostic>();
  for (const item of check?.diagnostics ?? []) {
    if (item.node && item.severity === "error" && !errors.has(item.node)) errors.set(item.node, item);
  }
  const typed = filter.trim().toLowerCase();
  const found = (node: FlowNode) =>
    !typed ||
    [
      node.name,
      node.type,
      textOf(node.value.description),
      ...(states[node.name]?.columns ?? []),
      ...Object.keys(check?.schemas[node.name]?.[""] ?? {}),
    ].some((text) => text.toLowerCase().includes(typed));
  // The selection lights up its lineage: everything it reads and everything that reads it.
  // The selection with everything upstream and downstream of it. A node on its own fades nothing.
  const focus = selected.length === 1 ? selected[0] : undefined;
  const lit = new Set(focus ? [focus, ...reach(graph, focus, "upstream"), ...reach(graph, focus, "downstream")] : []);
  const faded = (node: FlowNode) => !found(node) || (lit.size > 1 && !lit.has(node.name));
  const groupOf = (node: FlowNode) =>
    flow ? (node.value.group ? textOf(node.value.group) : undefined) : flowName(node.file);
  const boxOf = (node: FlowNode) => {
    const group = groupOf(node);
    return group && collapsed.includes(group) ? `box:${group}` : node.name;
  };

  const cards = new Map<string, CanvasCard>();
  for (const node of graph.nodes) {
    if (!inFlow(node)) continue;
    const group = groupOf(node);
    if (group && collapsed.includes(group)) {
      const members = graph.nodes.filter((other) => inFlow(other) && groupOf(other) === group);
      const tones = members.map((member) =>
        errors.has(member.name) ? "destructive" : statusOf(member.name, member, input).tone,
      );
      const tone =
        (["destructive", "info", "warning", "success"] as const).find((item) => tones.includes(item)) ?? "neutral";
      const stale = tones.filter((item) => item === "warning").length;
      cards.set(`box:${group}`, {
        id: `box:${group}`,
        title: group,
        type: "group",
        detail: plural(members.length, "node"),
        state: stale ? `${stale} need attention` : "Click to expand",
        tone,
        reason: members.map((member) => member.name).join(", "),
        outputs: [""],
        look: "box",
      });
      continue;
    }
    const error = errors.get(node.name);
    const status = statusOf(node.name, node, input);
    cards.set(node.name, {
      id: node.name,
      title: node.name,
      type: node.type,
      detail: detailOf(node, states[node.name]),
      ...status,
      checks: CHECK_TONE[states[node.name]?.check_status ?? "none"],
      outputs: node.outputs,
      group,
      dimmed: faded(node),
      error: error ? `${error.field ? `${error.field}: ` : ""}${error.message}` : undefined,
      tint: tintOf(node, input, legend),
    });
  }

  const edges = new Map<string, CanvasEdge>();
  for (const edge of graph.edges) {
    const [source, target] = [graph.byName[edge.source], graph.byName[edge.target]];
    if (!source || !target || !(inFlow(source) || inFlow(target))) continue;
    // A node of another flow is a dashed stub that leads to its flow.
    for (const other of [source, target]) {
      if (inFlow(other) || cards.has(other.name)) continue;
      cards.set(other.name, {
        id: other.name,
        title: other.name,
        type: other.type,
        detail: `in ${flowName(other.file)}`,
        state: "In another flow",
        tone: "neutral",
        reason: `Opens ${other.file}`,
        outputs: other.outputs,
        look: "stub",
        dimmed: faded(other),
      });
    }
    const [from, to] = [inFlow(source) ? boxOf(source) : source.name, inFlow(target) ? boxOf(target) : target.name];
    if (from === to) continue;
    const execution = input.run?.nodes.find((item) => item.node === edge.target);
    const named =
      !["input", "model", edge.source, edge.source.replace(".", "_")].includes(edge.local) &&
      (target.type === "sql" || target.type === "python");
    edges.set(`${from}.${edge.output}>${to}:${edge.local}`, {
      ...edge,
      source: from,
      target: to,
      output: from.startsWith("box:") ? "" : edge.output,
      ...(named ? { label: edge.local } : {}),
      active: execution?.status === "running",
    });
  }
  return { cards: [...cards.values()], edges: [...edges.values()], legend: [...legend] };
}
