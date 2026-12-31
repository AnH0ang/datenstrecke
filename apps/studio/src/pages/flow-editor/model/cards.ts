import { plural, t } from "@lingui/core/macro";

import type { FlowGraph, FlowNode } from "@/entities/flow";
import { flowName, groupLabel, groupsAround, isSingle, reach, singleOp } from "@/entities/flow";
import { executionTone, reasonText } from "@/entities/run";
import type { CheckRunOutput, Diagnostic, NodeState, RunGetOutput } from "@/shared/api";
import { language, word } from "@/shared/i18n";
import type { Tone } from "@/shared/kit";
import { ago, count, fixed, percent, rows, units } from "@/shared/lib/format";
import { capital, textOf } from "@/shared/lib/text";
import { type CanvasCard, type CanvasEdge, type CanvasNote, cardShape } from "@/widgets/flow-canvas";
import { opSummary } from "@/widgets/node-form";

import type { Found } from "./find";
import type { Folded } from "./folds";

export const COLORS = {
  status: t`Status`,
  checks: t`Check result`,
  age: t`Last build`,
  rows: t`Row count`,
  pool: t`Pool`,
  connection: t`Connection`,
  changes: t`Changes on the branch`,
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

/** A transform says how its last run went and whether it has to run again. */
function transformStatus(node: FlowNode, { check, states, run }: Known): Status {
  const execution = run?.nodes.find((item) => item.node === node.name);
  if (execution && !["reused", "inlined", "kept"].includes(execution.status)) {
    return {
      state: capital(word(execution.status)),
      tone: executionTone(execution.status),
      reason: execution.error || reasonText(execution.reason),
    };
  }
  if (!node.enabled)
    return { state: t`Disabled`, tone: "neutral", reason: t`No build runs it. What it wrote before stays as it is` };
  const [step, state] = [check?.steps[node.name], states[node.name]];
  const took = state?.last_duration;
  const why = step ? reasonText(step.reason) : "";
  if (!step) return { state: state?.last_status ? capital(word(state.last_status)) : "", tone: "neutral", reason: "" };
  if (step.action === "inline")
    return {
      state: t`Read through`,
      tone: "neutral",
      reason: t`What it writes keeps no snapshot. What reads that runs it`,
    };
  if (step.action === "keep") return { state: t`Held back`, tone: "neutral", reason: capital(why) };
  if (step.action === "build") {
    if (state?.last_status === "failed")
      return { state: t`Failed`, tone: "destructive", reason: t`${state.last_error}. Now: ${why}` };
    if (!state?.last_status) return { state: t`Never run`, tone: "neutral", reason: t`Build what it writes to run it` };
    return { state: t`Stale: ${why}`, tone: "warning", reason: t`It has to run again. Reason: ${why}` };
  }
  if (!step.settled) return { state: t`Not published yet`, tone: "warning", reason: why };
  return {
    state: t`Up to date`,
    tone: "success",
    reason: took
      ? t`What it writes is current. It took ${took < 10 ? fixed(took, 1) : Math.round(took)} s`
      : t`What it writes is current.`,
  };
}

/** A dataset says whether what it holds is current, and what its checks found. */
function dataStatus(node: FlowNode, { check, states, run }: Known): Status {
  const name = stepOf(node);
  const execution = run?.nodes.find((item) => item.node === name);
  if (execution && ["queued", "running", "waiting"].includes(execution.status)) {
    const words: Record<string, string> = {
      queued: t`Queued`,
      running: t`Being written`,
      waiting: t`Waits for approval`,
    };
    return {
      state: words[execution.status] ?? "",
      tone: executionTone(execution.status),
      reason: reasonText(execution.reason),
    };
  }
  const [step, state] = [check?.steps[name], states[node.name]];
  const why = step ? reasonText(step.reason) : "";
  const built = state?.snapshot ? t`Built ${ago(state.snapshot.built_at)}` : "";
  if (node.typed && node.value.stored !== true)
    return { state: t`Typed in`, tone: "neutral", reason: t`Its rows stand in the flow, so there is nothing to build` };
  if (step?.action === "keep")
    return {
      state: built || t`Never built`,
      tone: "neutral",
      reason: step.reason === "disabled" ? t`${name} is disabled, so this stays as it is` : capital(why),
    };
  if (!node.writer && (step ? step.action === "inline" : !state?.snapshot))
    return {
      state: t`Read in place`,
      tone: "neutral",
      reason: t`It is read from its connection each time and keeps no snapshot`,
    };
  if (node.value.stored === false)
    return { state: t`Read through`, tone: "neutral", reason: t`It keeps no snapshot. What reads it reads through it` };
  if (step?.action === "build") {
    if (!state?.snapshot) return { state: t`Never built`, tone: "neutral", reason: t`Build it to see what it holds` };
    return { state: t`Stale: ${why}`, tone: "warning", reason: t`Stale: ${why}. ${built}` };
  }
  if (step && !step.settled) {
    if (state?.check_status === "failed")
      return { state: t`Check failed`, tone: "destructive", reason: t`A check failed, so the pointer did not move` };
    if (state?.check_status === "waiting")
      return { state: t`Waits for approval`, tone: "warning", reason: t`A person has to approve the new snapshot` };
    return { state: t`Not published yet`, tone: "warning", reason: why };
  }
  if (step) return { state: built || t`Current`, tone: "success", reason: t`Current. ${built}` };
  if (state?.snapshot) return { state: built, tone: "neutral", reason: built };
  return { state: node.writer ? t`Never built` : t`Read in place`, tone: "neutral", reason: "" };
}

/** One status with its reason. A running build comes first, then what is wrong, then what is stale. */
export const statusOf = (node: FlowNode, known: Known): Status =>
  node.role === "transform" ? transformStatus(node, known) : dataStatus(node, known);

/** The share of odd rows that a `train_anomalies` transform expects without a setting. */
const SHARE = 0.01;
/** How many clusters are looked for: a number, or a range of which the best one is kept. */
function clustersShow(value: unknown): string {
  if (value === undefined) return "";
  return Array.isArray(value)
    ? t`${value[0]} to ${value.at(-1)} clusters`
    : plural(Number(value), { one: "# cluster", other: "# clusters" });
}

const shareShow = (value: number) => value.toLocaleString(language, { style: "percent", maximumSignificantDigits: 3 });

/** How far a forecast looks ahead, such as `7 days`. Without a step of its own, the rows say how long one is. */
function aheadShow({ horizon, every }: FlowNode["value"]): string {
  const steps = Number(horizon) || 0;
  const [, number, unit = "step"] = /^(?:(\d+)_)?(\w+?)s?$/.exec(textOf(every)) ?? [];
  return steps ? units(steps * Number(number ?? 1), unit) : "";
}

/** The second line of a card: one fact about what the node holds or does. */
function detailOf(node: FlowNode, state: NodeState | undefined): string {
  const { value, type } = node;
  const kind = word(node.kind);
  if (node.role === "dataset") {
    if (state?.version) return t`${kind} · version ${state.version}`;
    const metric = Object.entries(state?.metrics ?? {})[0];
    if (node.kind !== "table" && metric) return `${kind} · ${metric[0]} ${fixed(metric[1], 3)}`;
    if (node.typed) {
      const { rows: typed } = node.value.values as { rows?: unknown };
      return `${kind} · ${rows(Array.isArray(typed) ? typed.length : 0)}`;
    }
    if (node.foreign) return textOf(value.dataset) || t`another project`;
    if (node.external) {
      const { path } = (value.request ?? {}) as { path?: unknown };
      const place = textOf(value.path ?? value.table ?? path, "query");
      return [textOf(value.connection), place].filter(Boolean).join(" · ");
    }
    const known = state?.snapshot?.rows;
    return known === null || known === undefined ? kind : `${kind} · ${rows(known)}`;
  }
  const fact =
    type === "query"
      ? plural(Array.isArray(value.ops) ? value.ops.length : 0, { one: "# step", other: "# steps" })
      : type === "train"
        ? textOf(value.estimator).split(".").at(-1)
        : type === "train_auto"
          ? Array.isArray(value.algorithms) && value.algorithms.length
            ? plural(value.algorithms.length, { one: "# algorithm", other: "# algorithms" })
            : textOf(value.preset, "quick")
          : type === "split"
            ? Object.values((value.into as Record<string, number> | null) ?? {})
                .map((share) => percent(share))
                .join(" · ")
            : type === "python" || type === "train_python"
              ? typeof value.code === "string"
                ? plural(value.code.trimEnd().split("\n").length, { one: "# line", other: "# lines" })
                : textOf(value.function).split(":").at(-1)
              : type === "train_clusters"
                ? clustersShow(value.clusters)
                : type === "train_anomalies"
                  ? t`${shareShow(Number(value.share) || SHARE)} of the rows`
                  : type === "train_forecast" || type === "forecast"
                    ? aheadShow(value)
                    : isSingle(type)
                      ? opSummary(singleOp(node))
                      : "";
  return fact ? `${type} · ${textOf(fact)}` : type || t`unknown type`;
}

const CHECK_TONE: Record<string, { tone: Tone; label: string } | undefined> = {
  passed: { tone: "success", label: t`checks` },
  warned: { tone: "warning", label: t`checks` },
  failed: { tone: "destructive", label: t`checks` },
  waiting: { tone: "warning", label: t`approval` },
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
      return named(days < 1 ? t`last day` : days < 7 ? t`last week` : days < 30 ? t`last month` : t`older`);
    }
    case "rows": {
      const known = state?.snapshot?.rows;
      if (!data || known === null || known === undefined) return "var(--muted)";
      return named(
        known < 1000
          ? t`under ${count(1000)}`
          : known < 100_000
            ? t`under ${count(100_000)}`
            : known < 10_000_000
              ? t`under 10M`
              : t`10M and more`,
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
        detail: plural(members.length, { one: "# node", other: "# nodes" }),
        state: stale ? t`${stale} need attention` : t`Click to expand`,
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
        detail: t`in ${flowName(other.file)}`,
        state: t`In another flow`,
        tone: "neutral",
        reason: t`Opens ${other.file}`,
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
