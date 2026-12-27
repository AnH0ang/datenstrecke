import { type FlowNode, isReadable, nodeLabel, TRANSFORM_TYPES, type TransformType } from "@/entities/flow";
import { rank } from "@/shared/lib/rank";

/** What can be added to a flow: a dataset that is read from a connection, or a transform. */
export type Addition = TransformType | "dataset";
export type Family = "rows" | "models" | "connections";

export const FAMILIES: Record<Family, string> = { rows: "Rows", models: "Models", connections: "Connections" };

/**
 * The family of each addition, and the words that somebody may type who does not know its name. A new transform type
 * needs an entry here. The picker shows one family at a time, so it stays as long as its longest family.
 */
const ABOUT: Record<Addition, { family: Family; words: string[] }> = {
  dataset: {
    family: "connections",
    words: ["source", "input", "import", "load", "file", "table", "csv", "parquet", "excel", "database"],
  },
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

/** What usually comes next, by the type of transform that wrote a table. `input` was read from a connection. */
const NEXT: Record<string, TransformType[]> = {
  input: ["query", "sql", "python"],
  split: ["train", "predict", "query"],
  predict: ["query", "sync", "evaluate"],
};

export const EVERYTHING: Addition[] = ["dataset", ...TRANSFORM_TYPES];

/** The transforms that can read a dataset. Without one, everything that a flow is made of. */
export const additionsAfter = (source: FlowNode | undefined): Addition[] =>
  source ? (isReadable(source) ? (READERS[source.kind || "table"] ?? []) : []) : EVERYTHING;

/** At most three of the choices, the likeliest first. */
export function suggestionsFor(source: FlowNode | undefined, choices: Addition[]): Addition[] {
  const next: Addition[] = !source
    ? ["dataset", "query", "sql"]
    : source.kind === "table" || !source.kind
      ? (NEXT[source.type] ?? ["query", "split", "train"])
      : (READERS[source.kind] ?? []);
  return next.filter((choice) => choices.includes(choice)).slice(0, 3);
}

/** The families that a list of choices has something of, each with its choices. */
export const familiesOf = (choices: Addition[]) =>
  (Object.keys(FAMILIES) as Family[])
    .map((family) => ({ family, choices: choices.filter((choice) => ABOUT[choice].family === family) }))
    .filter((item) => item.choices.length > 0);

export const additionLabel = (choice: Addition) =>
  choice === "dataset" ? "Read files or a table from a connection" : nodeLabel(choice);

/** What a text finds, in every family. A choice goes first by its name, then by its label, then by its other words. */
export function additionsFind(choices: Addition[], text: string): Addition[] {
  const score = (choice: Addition) =>
    4 * rank(choice, text) + 2 * rank(additionLabel(choice), text) + rank(choice, text, ABOUT[choice].words);
  return choices.filter((choice) => score(choice) > 0).toSorted((a, b) => score(b) - score(a));
}
