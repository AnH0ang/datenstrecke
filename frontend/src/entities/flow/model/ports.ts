/** The ports of every transform type. The engine holds the same table in `datenstrecke/engine/transforms`. */

export type Kind = "dataset" | "model" | "evaluation";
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
export type FunctionPorts = { inputs: Record<string, string>; ports?: Record<string, string> | null };
export type Functions = Record<string, FunctionPorts>;

/** The port of the main dataset, on both sides. */
export const DATA = "data";

const dataset: Port = { kind: "dataset", required: true };
const model: Port = { kind: "model", required: true };
const rows = { [DATA]: "dataset" } as const;

const SIGNATURES: Record<string, Signature> = {
  query: { inputs: { [DATA]: dataset }, outputs: rows, more: { kind: "dataset", required: false } },
  sql: { inputs: {}, outputs: rows, more: { kind: "dataset", required: false } },
  split: { inputs: { [DATA]: dataset }, outputs: null, more: null },
  train: {
    inputs: { [DATA]: dataset, validation: { kind: "dataset", required: false } },
    outputs: { model: "model" },
    more: null,
  },
  predict: { inputs: { model, [DATA]: dataset }, outputs: rows, more: null },
  evaluate: { inputs: { model, [DATA]: dataset }, outputs: { evaluation: "evaluation" }, more: null },
  sync: { inputs: { [DATA]: dataset }, outputs: rows, more: null },
};
const UNKNOWN: Signature = { inputs: {}, outputs: null, more: { kind: null, required: false } };

const kindOf = (text: string): Kind => (text === "model" ? "model" : text === "evaluation" ? "evaluation" : "dataset");

/** The ports of one transform. A split has one output per part, a python transform what its function says. */
export function signatureOf(type: string, value: Record<string, unknown>, functions: Functions = {}): Signature {
  if (type === "split") {
    const into = typeof value.into === "object" && value.into !== null ? Object.keys(value.into) : [];
    return { ...(SIGNATURES.split as Signature), outputs: Object.fromEntries(into.map((part) => [part, "dataset"])) };
  }
  if (type === "python") {
    const found = typeof value.function === "string" ? functions[value.function] : undefined;
    if (!found) return UNKNOWN;
    return {
      inputs: Object.fromEntries(
        Object.entries(found.inputs).map(([name, takes]) => [name, takes === "model" ? model : dataset]),
      ),
      outputs: found.ports
        ? Object.fromEntries(Object.entries(found.ports).map(([port, kind]) => [port, kindOf(kind)]))
        : null,
      more: null,
    };
  }
  return SIGNATURES[type] ?? UNKNOWN;
}
