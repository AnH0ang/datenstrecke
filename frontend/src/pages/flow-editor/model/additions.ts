import {
  type FlowGraph,
  type FlowNode,
  isReadable,
  nodeLabel,
  TRANSFORM_TYPES,
  type TransformType,
} from "@/entities/flow";
import { rank } from "@/shared/lib/rank";

/** As many suggestions as are read at a glance. */
const MOST = 4;

/** What can be added to a flow: a dataset that is read from a connection, a table that is typed in, or a transform. */
export type Addition = TransformType | "dataset" | "table";
export type Family = "rows" | "models" | "connections";

export const FAMILIES: Record<Family, string> = { rows: "Rows", models: "Models", connections: "Connections" };

/**
 * The family of each addition, and the words that somebody may type who does not know its name. A new transform type
 * needs an entry here. The picker shows one family at a time, so it stays as long as its longest family.
 */
const ABOUT: Record<Addition, { family: Family; words: string[] }> = {
  dataset: {
    family: "connections",
    words: ["source", "input", "import", "load", "file", "csv", "parquet", "excel", "database"],
  },
  table: { family: "connections", words: ["type", "paste", "enter", "values", "lookup", "mapping", "spreadsheet"] },
  query: {
    family: "rows",
    words: ["filter", "sort", "select", "rename", "cast", "join", "group", "aggregate", "pivot", "concat", "unique"],
  },
  sql: { family: "rows", words: ["select", "join", "group", "aggregate", "window", "code"] },
  python: { family: "rows", words: ["code", "function", "script", "polars", "custom"] },
  split: { family: "rows", words: ["train", "test", "validation", "holdout", "sample", "partition"] },
  train: { family: "models", words: ["learn", "classification", "regression", "machine learning"] },
  train_auto: {
    family: "models",
    words: ["learn", "classification", "regression", "machine learning", "automl", "leaderboard", "ensemble", "tune"],
  },
  train_python: { family: "models", words: ["learn", "classification", "regression", "machine learning", "custom"] },
  predict: { family: "models", words: ["inference", "apply", "forecast"] },
  evaluate: { family: "models", words: ["metrics", "accuracy", "test", "compare"] },
  sync: { family: "connections", words: ["export", "write", "load", "publish", "database", "file"] },
};

/** The transforms that can read a dataset of each kind. */
const READERS: Record<string, TransformType[]> = {
  table: ["query", "sql", "python", "split", "train", "train_auto", "train_python", "predict", "evaluate", "sync"],
  model: ["predict", "evaluate", "python"],
  evaluation: ["python"],
};

/** Where a dataset is in a flow, as far as that says what comes next. */
type Place = "nothing" | "source" | "table" | "learn" | "measure" | "scored" | "model" | "evaluation";
const PLACES: Record<Place, string> = {
  nothing: "a start",
  source: "a source",
  table: "a table",
  learn: "a part to learn from",
  measure: "a part to measure on",
  scored: "scored rows",
  model: "a model",
  evaluation: "an evaluation",
};

/** How often each transform comes next, in parts of a hundred. This is what a project starts with. */
const USUAL: Record<Place, Partial<Record<Addition, number>>> = {
  nothing: { dataset: 60, table: 15, query: 10, sql: 8, python: 7 },
  source: { query: 55, sql: 20, python: 15, split: 6, sync: 4 },
  table: { query: 40, split: 14, train: 12, sql: 12, python: 10, predict: 6, sync: 6 },
  learn: { train: 50, train_python: 20, train_auto: 15, query: 10, python: 5 },
  measure: { evaluate: 60, predict: 25, python: 10, query: 5 },
  scored: { query: 40, sync: 30, evaluate: 12, sql: 10, python: 8 },
  model: { predict: 50, evaluate: 45, python: 5 },
  evaluation: { python: 100 },
};
/** How many choices of the project weigh as much as what is usual. */
const TRUST = 5;
/** Somebody who has evaluated a part already wants something else next. */
const AGAIN = 0.25;

function placeOf(source: FlowNode | undefined): Place {
  if (!source) return "nothing";
  if (source.kind === "model" || source.kind === "evaluation") return source.kind;
  if (source.type === "input") return "source";
  if (source.type === "predict") return "scored";
  if (source.type !== "split") return "table";
  return /train|learn|fit/.test(source.writer?.port ?? "") ? "learn" : "measure";
}

export const EVERYTHING: Addition[] = ["dataset", "table", ...TRANSFORM_TYPES];

/** The transforms that can read a dataset. Without one, everything that a flow is made of. */
export const additionsAfter = (source: FlowNode | undefined): Addition[] =>
  source ? (isReadable(source) ? (READERS[source.kind || "table"] ?? []) : []) : EVERYTHING;

export type Suggestion = { choice: Addition; reason: string };

/**
 * The likeliest choices, best first: what usually follows a dataset like this one, and more and more what this
 * project has done after such datasets. The reason says how often that was.
 */
export function suggestionsFor(source: FlowNode | undefined, choices: Addition[], graph: FlowGraph): Suggestion[] {
  const place = placeOf(source);
  const counts = new Map<Addition, number>();
  const here = new Set<Addition>();
  for (const { source: data, target, side } of graph.edges) {
    const [read, reader] = [graph.byName[data], graph.byName[target]];
    if (side !== "in" || !read || !reader) continue;
    const type = reader.type as TransformType;
    if (read === source) here.add(type);
    else if (placeOf(read) === place) counts.set(type, (counts.get(type) ?? 0) + 1);
  }
  const total = [...counts.values()].reduce((sum, count) => sum + count, 0);
  const score = (choice: Addition) =>
    ((((USUAL[place][choice] ?? 0) / 100) * TRUST + (counts.get(choice) ?? 0)) / (TRUST + total)) *
    (here.has(choice) ? AGAIN : 1);
  return choices
    .filter((choice) => score(choice) > 0)
    .toSorted((a, b) => score(b) - score(a))
    .slice(0, MOST)
    .map((choice) => {
      const count = counts.get(choice) ?? 0;
      return { choice, reason: count ? `${count}× after ${PLACES[place]}` : "" };
    });
}

/** The families that a list of choices has something of, each with its choices. */
export const familiesOf = (choices: Addition[]) =>
  (Object.keys(FAMILIES) as Family[])
    .map((family) => ({ family, choices: choices.filter((choice) => ABOUT[choice].family === family) }))
    .filter((item) => item.choices.length > 0);

export const additionLabel = (choice: Addition) =>
  choice === "dataset"
    ? "Read files or a table from a connection"
    : choice === "table"
      ? "Type or paste a small table"
      : nodeLabel(choice);

/** What a text finds, in every family. A choice goes first by its name, then by its label, then by its other words. */
export function additionsFind(choices: Addition[], text: string): Addition[] {
  const score = (choice: Addition) =>
    4 * rank(choice, text) + 2 * rank(additionLabel(choice), text) + rank(choice, text, ABOUT[choice].words);
  return choices.filter((choice) => score(choice) > 0).toSorted((a, b) => score(b) - score(a));
}
