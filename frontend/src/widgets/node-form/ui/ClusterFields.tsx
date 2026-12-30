/** The controls of a `train_clusters` transform: how many clusters there are, and what they are called. */
import { textOf } from "@/shared/lib/text";

import type { FieldProps } from "../model/field";
import { nodeSchema, optionsOf, useFlowSchema } from "../model/schema";
import { Choice, Rows, TextInput, toMapping } from "./inputs";

const USUAL: [number, number] = [2, 10];
const FIXED = 5;
/** What somebody typed as a number of clusters. The check says when it is too small or too large. */
const whole = (text: string, usual: number) => Math.round(Number(text)) || usual;

/** A number of clusters, or a range of which the best one is kept. */
export function ClustersField({ node, value, set, disabled, id }: FieldProps) {
  const { data } = useFlowSchema();
  const algorithms = optionsOf(nodeSchema("train_clusters", data?.$defs ?? {})?.properties?.algorithm);
  const searched = algorithms.find((item) => item.value === textOf(node.value.algorithm, "kmeans"))?.searched ?? true;
  const [low, high] = (Array.isArray(value) ? value : value === undefined ? USUAL : [2, value]) as [number, number];
  const number = (shown: number, label: string, change: (next: number) => void) => (
    <TextInput
      type="number"
      value={String(shown)}
      onCommit={(next) => change(whole(next, shown))}
      aria-label={label}
      className="w-20 shrink-0"
      disabled={disabled}
    />
  );
  if (!searched)
    return (
      <div className="flex items-center gap-2 text-sm">
        It finds the number itself, up to {number(high, "Most clusters", set)}
      </div>
    );
  const fixed = typeof value === "number";
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <Choice
        id={id}
        value={fixed ? "fixed" : "best"}
        options={[
          { value: "best", label: "The best number of a range" },
          { value: "fixed", label: "This number" },
        ]}
        onChange={(next) => set(next === "fixed" ? FIXED : USUAL)}
        className="min-w-56 flex-1"
        disabled={disabled}
      />
      {fixed ? (
        number(value, "Clusters", set)
      ) : (
        <span className="flex items-center gap-2">
          {number(low, "Fewest clusters", (next) => set([next, high]))}
          to
          {number(high, "Most clusters", (next) => set([low, next]))}
        </span>
      )}
    </div>
  );
}

/** What clusters are called, by their number. The largest one is the first. */
export function NamesField({ value, set, disabled }: FieldProps) {
  const entries = Object.entries((value ?? {}) as Record<string, string>);
  const free = Array.from({ length: entries.length + 1 }, (_, index) => String(index + 1)).find(
    (number) => !entries.some(([taken]) => taken === number),
  );
  return (
    <Rows
      entries={entries}
      onChange={(next) => set(next.length ? toMapping(next) : undefined)}
      add="Name a cluster"
      fresh={() => [free ?? "", ""]}
      disabled={disabled}
      row={([number, name], update) => (
        <>
          <TextInput
            type="number"
            value={number}
            onCommit={(next) => next && update([next, name])}
            aria-label="Number of the cluster"
            className="w-20 shrink-0"
            disabled={disabled}
          />
          <TextInput
            value={textOf(name)}
            onCommit={(next) => update([number, next])}
            aria-label={`Name of cluster ${number}`}
            placeholder={`Cluster ${number}`}
            disabled={disabled}
          />
        </>
      )}
    />
  );
}
