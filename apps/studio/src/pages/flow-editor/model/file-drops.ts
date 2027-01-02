import { type FlowGraph, type FlowNode, nameFree, type Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

/** What a file becomes that was dropped where a dataset or a file of this name is already. */
export type DropWay =
  /** It takes the place of the old one, on every branch. */
  | "replace"
  /** The dataset reads it from now on, on this branch. */
  | "switch"
  /** It gets a dataset of its own. */
  | "add";

/** A file that somebody has to decide about. */
export type Dropped = {
  file: File;
  /** The dataset that it was dropped on, or that reads a file with its name. */
  dataset?: string;
  /** The uploaded file that is there already. */
  before: string;
};

const suffixOf = (name: string) => name.match(/\.[^.]+$/)?.[0].toLowerCase() ?? "";

/** The uploaded file that a dataset reads. Nothing for a pattern, which reads several. */
export function uploadOf(node: FlowNode | undefined): string | undefined {
  if (!node || node.role !== "dataset" || node.writer || node.value.connection !== "project") return undefined;
  const path = textOf(node.value.path);
  return path && !/[*?[$]/.test(path) && suffixOf(path) ? path : undefined;
}

/** What has to be decided about a file. Nothing when it is simply new. */
export function droppedOn(
  graph: FlowGraph,
  file: File,
  onto: string | undefined,
  uploads: string[],
): Dropped | undefined {
  const target = onto ? graph.byName[onto] : undefined;
  const read = uploadOf(target);
  if (target && read) return { file, dataset: target.name, before: read };
  if (!uploads.includes(file.name)) return undefined;
  const reader = graph.nodes.find((node) => uploadOf(node) === file.name);
  return { file, before: file.name, ...(reader ? { dataset: reader.name } : {}) };
}

/** What can be done with it. A file of another format can't have the name of the old one. */
export function dropWays({ file, dataset, before }: Dropped): DropWay[] {
  const same = suffixOf(file.name) === suffixOf(before);
  return [...(same ? ["replace" as const] : []), ...(dataset ? ["switch" as const] : []), "add"];
}

/** A file of the same name is most likely its next version. Any other one leaves the old one alone. */
export const dropUsual = (dropped: Dropped): DropWay =>
  dropped.file.name === dropped.before || !dropped.dataset ? (dropWays(dropped)[0] ?? "add") : "switch";

/** A name that no uploaded file has: `sales.csv`, then `sales_2.csv`. */
export function uploadFree(name: string, uploads: string[]): string {
  const suffix = name.match(/\.[^.]+$/)?.[0] ?? "";
  const stem = name.slice(0, name.length - suffix.length);
  let [free, count] = [name, 1];
  while (uploads.includes(free)) free = `${stem}_${(count += 1)}${suffix}`;
  return free;
}

const GERMAN: Record<string, string> = { ä: "ae", ö: "oe", ü: "ue", ß: "ss" };

/** What a dataset is called that reads a file: `Umsätze 2026.csv` gives `umsaetze_2026`. */
export const datasetNamed = (file: string, taken: string[]): string =>
  nameFree(
    file
      .replace(/\.[^.]+$/, "")
      .toLowerCase()
      .replace(/[äöüß]/g, (letter) => GERMAN[letter] ?? letter)
      .normalize("NFKD")
      .replace(/\p{M}/gu, "")
      .replace(/[^a-z0-9_]+/g, "_")
      .replace(/^[^a-z]+|_+$/g, "") || "data",
    taken,
  );

/** The options of a dataset that reads another file now. They still fit when the format is the same. */
export const optionsKept = (value: Value, path: string): Value | undefined =>
  suffixOf(path) === suffixOf(textOf(value.path)) ? (value.options as Value | undefined) : undefined;

/** The columns that a dataset had and the new file lacks, and the other way round. */
export function columnsMoved(before: string[], now: string[]): { gone: string[]; fresh: string[] } {
  if (!before.length || !now.length) return { gone: [], fresh: [] };
  return {
    gone: before.filter((name) => !now.includes(name)),
    fresh: now.filter((name) => !before.includes(name)),
  };
}
