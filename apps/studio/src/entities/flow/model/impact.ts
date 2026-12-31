/** The columns that go away or change their type between two states of a project, and what reads them. */
import { type Known } from "./carry";
import { checksNaming, FEATURE, isTraining, type Place, type Spot, transformFollow } from "./follow";
import { type FlowGraph, type FlowNode, ordered } from "./graph";
import { columnParents, readersOf, resultsOf, spotKey } from "./lineage";

/** A project with what its check found. */
export type State = { graph: FlowGraph; known: Known };
export type Reader = {
  /** A transform, or a dataset with a check that names the column. */
  node: string;
  type: string;
  places: Place[];
  /**
   * What is left of it afterwards: it still names the column, it no longer does, it is gone itself, or nobody can tell
   * because it runs code.
   */
  now: "reads" | "changed" | "gone" | "unknown";
  /** The model learned from the column and only learns again on request, so until then it goes on expecting it. */
  kept: boolean;
};
export type Loss = Spot & {
  /** The type before, and the one after. Empty when the column is gone. */
  before: string;
  after: string;
  /** The dataset is gone with all of its columns, and the name of the column is empty. */
  whole: boolean;
  readers: Reader[];
  /** The columns after it that go with it, or change with it. */
  along: (Spot & { external: boolean })[];
};
export type Impact = { losses: Loss[]; unknown: string[] };

type Change = Spot & { before: string; after: string };

/** What a branch takes away from what is there today. Only the first dataset that loses a column has an entry. */
export function columnsLost(today: State, branch: State): Impact {
  const changes = new Map<string, Change>();
  const unknown: string[] = [];
  const gone: Loss[] = [];
  for (const node of ordered(today.graph)) {
    if (node.role !== "dataset" || node.kind !== "table") continue;
    const dataset = node.name;
    if (branch.graph.byName[dataset]?.role !== "dataset") {
      gone.push({
        dataset,
        column: "",
        before: "",
        after: "",
        whole: true,
        readers: readersOf(today.graph, dataset).map((reader) => readerOf(reader.node, [], branch, dataset, "")),
        along: node.external && node.writer ? [{ dataset, column: "", external: true }] : [],
      });
      continue;
    }
    const [before, after] = [today.known.schemas[dataset], branch.known.schemas[dataset]];
    if (!before || !after) {
      unknown.push(dataset);
      continue;
    }
    for (const [column, type] of Object.entries(before))
      if (after[column] !== type)
        changes.set(spotKey({ dataset, column }), { dataset, column, before: type, after: after[column] ?? "" });
  }
  const roots = [...changes.values()].filter(
    (change) => !columnParents(today.graph, change, today.known).some((parent) => changes.has(spotKey(parent))),
  );
  return { losses: [...gone, ...roots.map((root) => lossOf(root, changes, today, branch))], unknown };
}

/** Walks on from a column as long as the ones after it change as well. */
function lossOf(root: Change, changes: Map<string, Change>, today: State, branch: State): Loss {
  const [readers, along] = [new Map<string, Reader>(), new Map<string, Spot & { external: boolean }>()];
  const outside = ({ dataset }: Spot) => {
    const node = today.graph.byName[dataset];
    return Boolean(node?.external && node.writer);
  };
  const pending: Spot[] = [root];
  for (let spot = pending.shift(); spot; spot = pending.shift()) {
    const still = new Set(checksNaming(branch.graph, spot).map((item) => item.node));
    for (const { node, places } of checksNaming(today.graph, spot)) {
      const now = still.has(node) ? "reads" : branch.graph.byName[node] ? "changed" : "gone";
      readers.set(node, { node, type: "table", places, now, kept: false });
    }
    for (const { node, port } of readersOf(today.graph, spot.dataset)) {
      const followed = transformFollow(today.graph, node, port, spot.column, today.known);
      if (followed.places.length || followed.unknown) {
        const reader = readerOf(node, followed.places, branch, spot.dataset, spot.column);
        const old = readers.get(node.name);
        readers.set(node.name, old ? { ...old, places: [...old.places, ...reader.places] } : reader);
      }
      for (const { dataset, column } of resultsOf(node, followed)) {
        const next = { dataset, column };
        const key = spotKey(next);
        if (!changes.has(key) || along.has(key)) continue;
        along.set(key, { ...next, external: outside(next) });
        pending.push(next);
      }
    }
  }
  const own = outside(root) ? [{ dataset: root.dataset, column: root.column, external: true }] : [];
  return { ...root, whole: false, readers: [...readers.values()], along: [...own, ...along.values()] };
}

function readerOf(node: FlowNode, places: Place[], branch: State, dataset: string, column: string): Reader {
  const now = branch.graph.byName[node.name];
  const found: Reader = { node: node.name, type: node.type, places, now: "gone", kept: false };
  if (now?.role !== "transform") return found;
  const ports = now.inputs.filter((slot) => slot.data === dataset).map((slot) => slot.port);
  const followed = ports.map((port) => transformFollow(branch.graph, now, port, column, branch.known));
  const learner = isTraining(now.type) ? now : modelOf(branch.graph, now);
  const kept =
    learner !== undefined && learner.value.rebuild !== "auto" && places.some((place) => place.label === FEATURE);
  if (!ports.length) return { ...found, now: "changed", kept };
  // What uses the model needs the column for as long as the model does.
  if (!column || (kept && learner !== now) || followed.some((item) => item.places.length))
    return { ...found, now: "reads", kept };
  return { ...found, now: followed.some((item) => item.unknown) ? "unknown" : "changed", kept };
}

/** The transform that trains the model which another one uses. */
function modelOf(graph: FlowGraph, node: FlowNode): FlowNode | undefined {
  const model = node.inputs.find((slot) => slot.port === "model")?.data ?? "";
  return graph.byName[graph.byName[model]?.writer?.name ?? ""];
}
