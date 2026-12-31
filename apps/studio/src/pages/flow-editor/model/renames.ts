import { useEffect, useMemo } from "react";
import { create } from "zustand";

import { useEnvironment } from "@/entities/environment";
import {
  type Carried,
  columnCarry,
  type ColumnRename,
  type FlowGraph,
  type Known,
  ordered,
  renamesFind,
  renamesMerge,
} from "@/entities/flow";
import type { CheckRunOutput, NodeState } from "@/shared/api";

/** A new name that was noticed, with what was known while the old one still held. */
type Noticed = ColumnRename & { known: Known };
type Memory = { key: string; last: Known; compared: boolean; open: Noticed[] };

const NOTHING: Memory = { key: "", last: { schemas: {}, ops: {} }, compared: false, open: [] };
/** It outlives the page, because most columns get their new name in the query builder, which is another one. */
const useMemory = create<Memory>(() => NOTHING);

/** The first new name that something after its dataset does not know about yet. */
function dueOf(graph: FlowGraph, open: Noticed[]): (Noticed & Carried) | undefined {
  for (const item of open) {
    const carried = columnCarry(graph, item.dataset, item.from, item.to, item.known);
    if (carried.edits.length) return { ...item, ...carried };
  }
  return undefined;
}

/**
 * Notices when a column of a dataset has another name than in the check before, or than in the current snapshot.
 * Gives the first of them that something after it does not know about yet.
 */
export function useRenames(graph: FlowGraph, check: CheckRunOutput | undefined, states: Record<string, NodeState>) {
  const { project, branch } = useEnvironment();
  const key = `${project}@${branch}`;
  const open = useMemory((state) => (state.key === key ? state.open : NOTHING.open));

  useEffect(() => {
    if (!check) return;
    const memory = useMemory.getState().key === key ? useMemory.getState() : { ...NOTHING, key };
    const order = ordered(graph).flatMap((node) => (node.role === "dataset" ? [node.name] : []));
    const noticed = (known: Known) =>
      renamesFind(known.schemas, check.schemas, order).map((item) => ({ ...item, known }));
    const found = noticed(memory.last);
    // The first time, the snapshots say what the columns were called. They do not know the types.
    const built = Object.values(states).filter((state) => state.role === "dataset" && state.columns.length);
    const compared = memory.compared || built.length > 0;
    if (compared && !memory.compared) {
      const schemas = Object.fromEntries(
        built.map((state) => [state.node, Object.fromEntries(state.columns.map((name) => [name, ""]))]),
      );
      found.push(...noticed({ schemas: { ...check.schemas, ...schemas }, ops: check.ops }));
    }
    useMemory.setState({
      key,
      compared,
      // A dataset without a schema has an error now. What it had before still counts.
      last: { schemas: { ...memory.last.schemas, ...check.schemas }, ops: { ...memory.last.ops, ...check.ops } },
      open: renamesMerge(memory.open, found),
    });
    // The graph changes with every key press, and the check follows.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [check, states, key]);

  const due = useMemo(() => dueOf(graph, open), [graph, open]);
  const dismiss = (gone: ColumnRename) =>
    useMemory.setState({
      open: open.filter((item) => item.dataset !== gone.dataset || item.from !== gone.from),
    });
  return { due, dismiss };
}
