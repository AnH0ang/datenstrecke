/**
 * The ports of every transform type. The engine holds the same table in `datenstrecke/engine/transforms`, and sends the
 * ports of the types that are not here.
 */
import { pluginOf } from "./plugins";
import { codeRead } from "./python";

export type Kind = "table" | "model" | "evaluation";
/** What an input takes. A kind of null takes what the code asks for. */
export type Port = { kind: Kind | null; required: boolean };
export type Signature = {
  inputs: Record<string, Port>;
  /** Null means that only the code knows. */
  outputs: Record<string, Kind> | null;
  /** What an input with another name must be. Null means that no other input may be named. */
  more: Port | null;
};
/** A Python function of the project: what its arguments take and what its results are. */
export type FunctionPorts = { inputs: Record<string, string>; ports: Record<string, string> };
export type Functions = Record<string, FunctionPorts>;

/** The port of the main table, on both sides. */
export const DATA = "data";
/** The port of the second table of a join. */
export const OTHER = "other";

const table: Port = { kind: "table", required: true };
const model: Port = { kind: "model", required: true };
const rows = { [DATA]: "table" } as const;
const training: Signature = {
  inputs: { [DATA]: table, validation: { kind: "table", required: false } },
  outputs: { model: "model" },
  more: null,
};

/**
 * A model that learns without a target has nothing to be measured by, and one that forecasts is measured by the end of
 * its own series. Neither takes rows for that.
 */
const alone: Signature = { inputs: { [DATA]: table }, outputs: { model: "model" }, more: null };

const SIGNATURES: Record<string, Signature> = {
  query: { inputs: { [DATA]: table }, outputs: rows, more: { kind: "table", required: false } },
  sql: { inputs: {}, outputs: rows, more: { kind: "table", required: false } },
  split: { inputs: { [DATA]: table }, outputs: null, more: null },
  train: training,
  train_auto: training,
  train_python: training,
  train_clusters: alone,
  train_anomalies: alone,
  train_forecast: alone,
  predict: { inputs: { model, [DATA]: table }, outputs: rows, more: null },
  forecast: {
    inputs: { model, [DATA]: table, future: { kind: "table", required: false } },
    outputs: rows,
    more: null,
  },
  evaluate: { inputs: { model, [DATA]: table }, outputs: { evaluation: "evaluation" }, more: null },
  sync: { inputs: { [DATA]: table }, outputs: rows, more: null },
};
const two: Signature = { inputs: { [DATA]: table, [OTHER]: table }, outputs: rows, more: null };
const one: Signature = { inputs: { [DATA]: table }, outputs: rows, more: null };
/**
 * Ops of the query builder that are transforms of their own as well: their ports, and the outputs for rows that they
 * leave out, by the setting that names them in a query. Such an output is there once it has a dataset.
 */
export const SINGLES: Record<string, { ports: Signature; spare?: Record<string, string> }> = {
  filter: { ports: one, spare: { rest: "rest" } },
  sort: { ports: one },
  top: { ports: one },
  limit: { ports: one },
  sample: { ports: one },
  unique: { ports: one },
  group_by: { ports: one },
  window: { ports: one },
  pivot: { ports: one },
  unpivot: { ports: one },
  transpose: { ports: one },
  join: { ports: two, spare: { unmatched: "unmatched", unmatched_with: "unmatched_other" } },
  join_asof: { ports: two },
  join_fuzzy: { ports: two },
  join_near: { ports: two },
  join_area: { ports: two },
  concat: { ports: { ...one, more: { kind: "table", required: false } } },
  compare_rows: { ports: two },
  resample: { ports: one },
};
export const isSingle = (type: string) => type in SINGLES;

const LAZY = new Set(["query", "sql", "python", "split", "predict", "sync", ...Object.keys(SINGLES)]);
/** Whether a transform is only a plan. Its rows show without a build, and what it writes can go without a snapshot. */
export const isLazy = (type: string) => LAZY.has(type) || Boolean(pluginOf(type)?.lazy);

const UNKNOWN: Signature = { inputs: {}, outputs: null, more: { kind: null, required: false } };

const kindOf = (text: string): Kind => (text === "model" ? "model" : text === "evaluation" ? "evaluation" : "table");

/** The fields of an op that name an output of its own, for rows that it leaves out. */
const LEFT_OUT: Record<string, string[]> = { filter: ["rest"], join: ["unmatched", "unmatched_with"] };

/** The outputs that the ops of a query name besides `data`, each with its place in the op. */
export function outputsNamed(ops: unknown): { port: string; index: number; op: string; field: string }[] {
  if (!Array.isArray(ops)) return [];
  return ops.flatMap((item: unknown, index) =>
    Object.entries(LEFT_OUT).flatMap(([op, fields]) => {
      const inner = (item as Record<string, unknown> | null)?.[op];
      if (typeof inner !== "object" || inner === null) return [];
      return fields.flatMap((field) => {
        const port = (inner as Record<string, unknown>)[field];
        return typeof port === "string" && port ? [{ port, index, op, field }] : [];
      });
    }),
  );
}

/** The ports of one transform. A split has one output per part, a python transform what its function says. */
export function signatureOf(type: string, value: Record<string, unknown>, functions: Functions = {}): Signature {
  if (type === "split") {
    const into = typeof value.into === "object" && value.into !== null ? Object.keys(value.into) : [];
    return { ...(SIGNATURES.split as Signature), outputs: Object.fromEntries(into.map((part) => [part, "table"])) };
  }
  if (type === "query") {
    const others = outputsNamed(value.ops).map(({ port }) => [port, "table"] as const);
    return { ...(SIGNATURES.query as Signature), outputs: { ...rows, ...Object.fromEntries(others) } };
  }
  const single = SINGLES[type];
  if (single) {
    const wired = (value.outputs ?? {}) as Record<string, unknown>;
    const spare = Object.values(single.spare ?? {}).filter((port) => port in wired);
    return { ...single.ports, outputs: { ...rows, ...Object.fromEntries(spare.map((port) => [port, "table"])) } };
  }
  if (type === "python") {
    const own = typeof value.code === "string";
    const found = own ? codeRead(value.code as string) : functions[String(value.function)];
    if (!found) return UNKNOWN;
    return {
      inputs: Object.fromEntries(
        Object.entries(found.inputs).map(([name, takes]) => [name, takes === "model" ? model : table]),
      ),
      outputs: Object.fromEntries(Object.entries(found.ports).map(([port, kind]) => [port, kindOf(kind)])),
      // A new input of code is a new argument, which the edit writes along. Another function is not touched.
      more: own ? { kind: null, required: false } : null,
    };
  }
  return SIGNATURES[type] ?? pluginOf(type)?.ports ?? UNKNOWN;
}
