import { plural, t } from "@lingui/core/macro";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import {
  type FlowNode,
  nodeSet,
  opsSet,
  stepsAlone,
  stepsCopy,
  stepsPaste,
  useFlowDocument,
  type Value,
} from "@/entities/flow";

import { type Fields, idsFollow, stepsInsert, stepsMove, stepsSet, stepsSettle } from "./steps";

const range = (one: number, other: number) =>
  Array.from({ length: Math.abs(one - other) + 1 }, (_, index) => Math.min(one, other) + index);

/** The steps of a query transform, which of them is open, and everything that can be done with them. */
export function useSteps(node: FlowNode) {
  const { step } = useSearch({ strict: false }) as { step?: number };
  const navigate = useNavigate();
  const edit = useFlowDocument((state) => state.edit);
  const ops = useMemo(() => (Array.isArray(node.value.ops) ? (node.value.ops as Value[]) : []), [node]);
  const known = useRef<{ ops: Value[]; ids: number[] }>({ ops: [], ids: [] });
  const ids = useMemo(() => {
    if (known.current.ops !== ops) known.current = { ops, ids: idsFollow(known.current, ops) };
    return known.current.ids;
  }, [ops]);
  // Picked by their names, so that they stay picked when they move.
  const [names, setNames] = useState<number[]>([]);
  const picked = ids.flatMap((id, index) => (names.includes(id) ? [index] : []));

  // -1 stands for the input, before any step.
  const at = Math.min(step ?? ops.length - 1, ops.length - 1);
  const go = (index: number) =>
    void navigate({ to: ".", search: ((before: object) => ({ ...before, step: index })) as never, replace: true });
  const save = (next: Value[], tag?: string) => edit((files) => opsSet(files, node.name, next), tag);
  const pick = (indexes: number[]) => setNames(indexes.flatMap((index) => ids[index] ?? []));

  /** Moves some steps to the place of another one. They are written twice, so that a moved line keeps its comments. */
  const place = (moving: number[], from: number, to: number) => {
    if (to < 0 || to >= ops.length || moving.includes(to)) return;
    const moved = stepsMove(ops, moving, from, to);
    const settled = stepsSettle(moved.ops, moved.start, moving.length);
    edit((files) => nodeSet(nodeSet(files, node.name, ["ops"], moved.ops), node.name, ["ops"], settled));
    go(moved.start + moving.indexOf(from));
  };
  /** What an action on a step is for: the step, or all that are picked when it is one of them. */
  const meant = (index: number) => (picked.includes(index) ? picked : [index]);

  return {
    ops,
    ids,
    at,
    picked,
    meant,
    pick,
    /** Opens a step. With a modifier key it is picked instead, alone or with all steps from the last one on. */
    open: (index: number, keys?: { shiftKey: boolean; metaKey: boolean; ctrlKey: boolean }) => {
      const last = names.length ? ids.indexOf(names.at(-1) ?? 0) : at;
      if (keys?.shiftKey) pick([...new Set([...picked, ...range(Math.max(last, 0), index)])]);
      else if (keys?.metaKey || keys?.ctrlKey)
        pick(picked.includes(index) ? picked.filter((other) => other !== index) : [...picked, index]);
      else {
        setNames([]);
        go(index);
      }
    },
    /** A new step in front of the step `before`, which is then open. */
    insert: (op: Value, before = at + 1) => {
      save(stepsInsert(ops, before, [op]));
      go(before);
    },
    change: (index: number, op: Value) =>
      save(
        ops.map((item, other) => (other === index ? op : item)),
        `op.${node.name}.${index}`,
      ),
    set: (indexes: number[], fields: { [K in keyof Fields]: Fields[K] | undefined }) =>
      save(stepsSet(ops, indexes, fields)),
    remove: (indexes: number[]) => {
      save(ops.filter((_, index) => !indexes.includes(index)));
      go(Math.max(Math.min(...indexes) - 1, -1));
    },
    duplicate: (indexes: number[]) => {
      const after = Math.max(...indexes) + 1;
      save(stepsInsert(ops, after, stepsAlone(indexes.map((index) => structuredClone(ops[index] as Value)))));
      go(after);
    },
    /** A step was dropped on the place of another one. */
    drop: (id: number, over: number) => {
      const from = ids.indexOf(id);
      place(meant(from), from, ids.indexOf(over));
    },
    shift: (indexes: number[], by: 1 | -1) => {
      const from = by > 0 ? Math.max(...indexes) : Math.min(...indexes);
      place(indexes, from, from + by);
    },
    text: (indexes: number[]) =>
      stepsCopy(
        indexes.map((index) => ops[index] as Value),
        (node.value.inputs ?? {}) as Record<string, string>,
      ),
    /** Puts copied steps behind the open one. */
    paste: (text: string) => {
      const pasted = stepsPaste(useFlowDocument.getState().files, node.name, at + 1, text);
      if (!pasted.count) return void toast.error(t`The clipboard holds no steps`);
      edit(() => pasted.files);
      go(at + pasted.count);
      return void toast.success(t`${plural(pasted.count, { one: "# step", other: "# steps" })} pasted`);
    },
  };
}

export type Steps = ReturnType<typeof useSteps>;
