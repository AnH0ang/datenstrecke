import { t } from "@lingui/core/macro";

import {
  type BuiltIn,
  type FlowGraph,
  type FlowNode,
  isReadable,
  nodeLabel,
  type Plugin,
  TRANSFORM_TYPES,
  type TransformType,
} from "@/entities/flow";
import { rank } from "@/shared/lib/rank";

/** As many suggestions as are read at a glance. */
const MOST = 4;

/** What can be added to a flow: a dataset that is read from a connection, a table that is typed in, or a transform. */
export type Addition = TransformType | "dataset" | "table";
export type Family = "steps" | "rows" | "combine" | "reshape" | "models" | "connections" | "plugins";

export const FAMILIES: Record<Family, string> = {
  steps: t`Steps and code`,
  rows: t`Rows`,
  combine: t`Combine`,
  reshape: t`Reshape`,
  models: t`Models`,
  connections: t`Connections`,
  plugins: t`From packages`,
};

/**
 * The family of each addition, and the words that somebody may type who does not know its name. A new transform type
 * needs an entry here. The picker shows one family at a time, so it stays as long as its longest family.
 */
const ABOUT: Record<BuiltIn | "dataset" | "table", { family: Family; words: string[] }> = {
  dataset: {
    family: "connections",
    words: [
      "source",
      "input",
      "import",
      "load",
      "file",
      "csv",
      "parquet",
      "excel",
      "database",
      "api",
      "rest",
      "url",
      "sftp",
    ],
  },
  table: { family: "connections", words: ["type", "paste", "enter", "values", "lookup", "mapping", "spreadsheet"] },
  query: {
    family: "steps",
    words:
      "prepare clean steps filter sort select rename cast join group aggregate pivot concat unique dates text replace bin".split(
        " ",
      ),
  },
  sql: { family: "steps", words: ["select", "join", "group", "aggregate", "window", "code"] },
  python: { family: "steps", words: ["code", "function", "script", "polars", "custom"] },
  filter: { family: "rows", words: ["where", "condition", "rule", "keep", "remove", "split"] },
  sort: { family: "rows", words: ["order", "rank"] },
  top: { family: "rows", words: ["first", "largest", "newest", "best", "limit", "rank"] },
  limit: { family: "rows", words: ["first", "head", "maximum", "cut"] },
  sample: { family: "rows", words: ["random", "stratified", "subset"] },
  unique: { family: "rows", words: ["distinct", "duplicates", "deduplicate"] },
  split: { family: "rows", words: ["train", "test", "validation", "holdout", "sample", "partition"] },
  join: { family: "combine", words: ["merge", "lookup", "match", "combine", "left", "inner"] },
  join_asof: { family: "combine", words: ["time", "nearest", "last", "previous"] },
  join_fuzzy: { family: "combine", words: ["similar", "typo", "spelling", "names", "match"] },
  join_near: { family: "combine", words: ["geo", "distance", "coordinates", "map", "nearest", "spatial"] },
  join_area: { family: "combine", words: ["geo", "polygon", "region", "map", "inside", "spatial"] },
  concat: { family: "combine", words: ["stack", "append", "union", "combine", "rows"] },
  compare_rows: { family: "combine", words: ["intersect", "except", "minus", "difference", "changes", "common"] },
  resample: { family: "reshape", words: ["time", "steps", "gaps", "grid", "hourly", "daily", "monthly", "series"] },
  group_by: { family: "reshape", words: ["aggregate", "sum", "count", "average", "total", "summarize"] },
  window: { family: "reshape", words: ["rank", "lag", "lead", "running", "moving", "cumulative"] },
  pivot: { family: "reshape", words: ["crosstab", "wide", "columns"] },
  unpivot: { family: "reshape", words: ["melt", "long", "tidy", "columns", "rows"] },
  transpose: { family: "reshape", words: ["swap", "flip", "rotate", "turn", "columns", "rows"] },
  train: { family: "models", words: ["learn", "classification", "regression", "machine learning"] },
  train_auto: {
    family: "models",
    words: ["learn", "classification", "regression", "machine learning", "automl", "leaderboard", "ensemble", "tune"],
  },
  train_python: { family: "models", words: ["learn", "classification", "regression", "machine learning", "custom"] },
  train_clusters: {
    family: "models",
    words: ["learn", "clustering", "segments", "groups", "similar", "k-means", "gaussian mixture", "machine learning"],
  },
  train_anomalies: {
    family: "models",
    words: ["learn", "outliers", "unusual", "strange", "fraud", "isolation forest", "machine learning"],
  },
  train_forecast: {
    family: "models",
    words: ["learn", "time series", "future", "demand", "trend", "season", "arima", "exponential smoothing"],
  },
  predict: { family: "models", words: ["inference", "apply"] },
  forecast: { family: "models", words: ["future", "ahead", "next", "time series", "inference"] },
  evaluate: { family: "models", words: ["metrics", "accuracy", "test", "compare"] },
  sync: { family: "connections", words: ["export", "write", "load", "publish", "database", "file"] },
};

/** A type without an entry comes from a plugin. */
const aboutOf = (choice: Addition) =>
  (ABOUT[choice as BuiltIn] as (typeof ABOUT)[BuiltIn] | undefined) ?? {
    family: "plugins" as const,
    words: choice.split("_"),
  };

/** The transforms that can read a dataset of each kind. */
const READERS: Record<string, TransformType[]> = {
  // Everything reads a table.
  table: TRANSFORM_TYPES,
  model: ["predict", "forecast", "evaluate", "python"],
  evaluation: ["python"],
};

/** Where a dataset is in a flow, as far as that says what comes next. */
type Place = "nothing" | "source" | "table" | "learn" | "measure" | "scored" | "model" | "evaluation";
const PLACES: Record<Place, string> = {
  nothing: t`a start`,
  source: t`a source`,
  table: t`a table`,
  learn: t`a part to learn from`,
  measure: t`a part to measure on`,
  scored: t`scored rows`,
  model: t`a model`,
  evaluation: t`an evaluation`,
};

/** How often each transform comes next, in parts of a hundred. This is what a project starts with. */
const USUAL: Record<Place, Partial<Record<Addition, number>>> = {
  nothing: { dataset: 60, table: 15, query: 10, sql: 8, python: 7 },
  source: { query: 40, join: 14, filter: 12, sql: 10, python: 8, group_by: 7, concat: 4, split: 3, sync: 2 },
  table: {
    query: 28,
    join: 14,
    group_by: 12,
    split: 10,
    train: 10,
    sql: 8,
    python: 7,
    sync: 5,
    predict: 4,
    train_clusters: 3,
    filter: 2,
  },
  learn: { train: 50, train_python: 20, train_auto: 15, query: 10, python: 5 },
  measure: { evaluate: 60, predict: 25, python: 10, query: 5 },
  scored: { query: 30, sync: 28, top: 14, evaluate: 12, sql: 9, python: 7 },
  model: { predict: 50, forecast: 50, evaluate: 45, python: 5 },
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
  if (source.type === "predict" || source.type === "forecast") return "scored";
  if (source.type !== "split") return "table";
  return /train|learn|fit/.test(source.writer?.port ?? "") ? "learn" : "measure";
}

export const EVERYTHING: Addition[] = ["dataset", "table", ...TRANSFORM_TYPES];

/** Whether a transform of a plugin has an input for a kind of dataset. */
const takes = ({ ports: { inputs, more } }: Plugin, kind: string) =>
  [...Object.values(inputs), ...(more ? [more] : [])].some((port) => !port.kind || port.kind === kind);

/** The transforms whose models learn without a target, so that nothing can be measured by one. */
const UNLABELED = new Set(["train_clusters", "train_anomalies"]);

/** Whether a transform can do something with the model that a transform of this type writes. */
function fits(reader: TransformType, trainer: string): boolean {
  if (reader === "evaluate") return !UNLABELED.has(trainer);
  if (reader === "forecast") return trainer === "train_forecast";
  return reader !== "predict" || trainer !== "train_forecast";
}

/** The transforms that can read a dataset. Without one, everything that a flow is made of. */
export function additionsAfter(source: FlowNode | undefined, plugins: Plugin[] = []): Addition[] {
  if (!source) return [...EVERYTHING, ...plugins.map(({ type }) => type)];
  if (!isReadable(source)) return [];
  const kind = source.kind || "table";
  const known = (READERS[kind] ?? []).filter((type) => kind !== "model" || fits(type, source.type));
  return [...known, ...plugins.filter((plugin) => takes(plugin, kind)).map(({ type }) => type)];
}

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
      return { choice, reason: count ? t`${count}× after ${PLACES[place]}` : "" };
    });
}

/** The families that a list of choices has something of, each with its choices. */
export const familiesOf = (choices: Addition[]) =>
  (Object.keys(FAMILIES) as Family[])
    .map((family) => ({ family, choices: choices.filter((choice) => aboutOf(choice).family === family) }))
    .filter((item) => item.choices.length > 0);

export const additionLabel = (choice: Addition) =>
  choice === "dataset"
    ? t`Read files, a table or a web service`
    : choice === "table"
      ? t`Type or paste a small table`
      : nodeLabel(choice);

/** What a text finds, in every family. A choice goes first by its name, then by its label, then by its other words. */
export function additionsFind(choices: Addition[], text: string): Addition[] {
  const score = (choice: Addition) =>
    (choice === text ? 10 : 0) +
    4 * rank(choice, text) +
    2 * rank(additionLabel(choice), text) +
    rank(choice, text, aboutOf(choice).words);
  return choices.filter((choice) => score(choice) > 0).toSorted((a, b) => score(b) - score(a));
}
